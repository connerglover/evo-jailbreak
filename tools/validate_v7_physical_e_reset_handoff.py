"""Probe a guarded deferred Reset RAM handoff on the saved E-bound GCFIXC guest.

This is an emulator experiment. The native request requires the active
GCFIXC and durable EVCKPA checkpoint. It records what happens with no keys
after the request, plus a separate Enter control. It never opens USB hardware.
"""

from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

import cbor2

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import bytes_literal, compile_payload
from build_resident_reset_request import build
from validate_gd11_recovery_writer import native_result
from validate_archive_wrap import HOME_SHA256, KEYS as PYTHON_KEYS, run
from validate_v7_physical_order_dual_migration import SOURCE as USER_SOURCE


SOURCE = ROOT / ".build/guest-resident-bundle-8xjxqkej/working.flash"
SOURCE_SHA256 = "b1c2b636ac4345fe2a341b71b7e4bf296c9895653e781865946902de0cf33ed6"
PACKAGE = ROOT / ".build/v7-physical-E-rebound-96xbmcve/grouped"
PROTECTED = slice(16 + 0x380000, 16 + 0x1000000)


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def user_hashes(image: bytes) -> Counter[str]:
    return Counter(digest(image[16 + item.data:16 + item.header + 44])
                   for item in entries(image)
                   if item.status == 255 and item.name not in
                   {"GCFIXB", "GCFIXD", "GCFIXE", "GCFIXC", "EVSA", "EVSB",
                    "EVSC", "EVSD", "EVCKPA"})


def run_python(output: Path, label: str, flash: Path, program: Path,
               sender: Path, cli: Path, bundle: Path) -> tuple[str, Path]:
    sent = output / f"{label}-sent.state"
    run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
        str(program), "GCRESET", str(sent))
    state = output / f"{label}-run.state"
    report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", PYTHON_KEYS, "--max-cycles", "900000000",
                 "--save-state", str(state),
                 "--screenshot", str(output / f"{label}-run.png"))
    return report, state


def main() -> dict:
    original = SOURCE.read_bytes()
    users = user_hashes(USER_SOURCE.read_bytes())
    if (digest(original) != SOURCE_SHA256 or sum(users.values()) != 13 or
            user_hashes(original) != users or
            len([item for item in entries(original)
                 if item.name in ("GCFIXC", "EVCKPA") and item.status == 255]) != 2):
        raise RuntimeError("saved E-bound GCFIXC or 13 user records differ")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-E-reset-handoff-", dir=ROOT / ".build"))
    program = output / "GCRESET.py"
    built = build(program, SOURCE, PACKAGE)
    flash = output / "working.flash"
    shutil.copyfile(SOURCE, flash)
    before = flash.read_bytes()
    report, state = run_python(output, "positive", flash, program,
                               sender, cli, bundle)
    after = flash.read_bytes()
    if ("resets: 1 " not in report or after[PROTECTED] != before[PROTECTED] or
            user_hashes(after) != users):
        raise RuntimeError("guarded deferred reset failed or changed protected flash")
    idle_state = output / "idle.state"
    idle_screen = output / "idle.png"
    idle_report = run(output / "idle.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(state),
                      "--keys", "wait=3000", "--max-cycles", "800000000",
                      "--save-state", str(idle_state), "--screenshot", str(idle_screen))
    idle_hash = digest(idle_screen.read_bytes())
    entered_screen = output / "entered.png"
    entered_report = run(output / "entered.txt", str(cli), "run", str(bundle),
                         "--flash-file", str(flash), "--load-state", str(state),
                         "--keys", "enter wait=300", "--max-cycles", "300000000",
                         "--screenshot", str(entered_screen))
    entered_hash = digest(entered_screen.read_bytes())
    if ("resets: 1 " not in idle_report or
            "resets: 1 " not in entered_report or
            entered_hash != HOME_SHA256 or
            flash.read_bytes()[PROTECTED] != original[PROTECTED]):
        raise RuntimeError("no-key/Enter recovery control or protected flash differs")

    # A missing durable checkpoint must refuse before issuing the clear.
    checkpoint = next(item for item in entries(original)
                      if item.name == "EVCKPA" and item.status == 255)
    damaged = bytearray(original)
    damaged[16 + checkpoint.data + checkpoint.length - 1] ^= 1
    refused_flash = output / "bad-checkpoint.flash"
    refused_flash.write_bytes(damaged)
    refusal_report, _ = run_python(output, "bad-checkpoint", refused_flash,
                                   program, sender, cli, bundle)
    if ("resets: 0 " not in refusal_report or
            native_result(output / "bad-checkpoint-run.png") != 47 or
            refused_flash.read_bytes()[PROTECTED] != bytes(damaged)[PROTECTED] or
            user_hashes(refused_flash.read_bytes()) != users):
        raise RuntimeError("missing-checkpoint refusal reset or changed Archive")

    # A plain system reset might skip the acknowledgement screen. Treat it as
    # equivalent only if it also removes the RAM Python installer program.
    source_path = output / "native/reset.c"
    direct_source = source_path.read_text(encoding="utf-8")
    call = "((void (*)(uint32_t))0x00118725u)(12u);"
    if direct_source.count(call) != 1:
        raise RuntimeError("deferred reset source call changed")
    direct_source = direct_source.replace(call,
        "*(volatile uint32_t *)0xe000ed0cu = 0x05fa0004u; "
        "__asm volatile(\"dsb; isb\"); for (;;) { }")
    direct_c = output / "direct-system-reset.c"
    direct_c.write_text(direct_source, encoding="utf-8")
    direct_native, _ = compile_payload(direct_c, output / "direct-native")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    direct_program = output / "DRESET.py"
    direct_program.write_text("# Disposable guest-only system-reset control.\n" +
                              template.replace("__PAYLOAD_BYTES__",
                                               bytes_literal(direct_native)),
                              encoding="utf-8")
    direct_flash = output / "direct.flash"
    shutil.copyfile(SOURCE, direct_flash)
    direct_report, direct_state = run_python(output, "direct", direct_flash,
                                             direct_program, sender, cli, bundle)
    direct_screen = output / "direct-run.png"
    direct_home = digest(direct_screen.read_bytes()) == HOME_SHA256
    directory = output / "direct-directory.cbor"
    run(output / "direct-directory.txt", str(cli), "run", str(bundle),
        "--flash-file", str(direct_flash), "--load-state", str(direct_state),
        "--usb-get", "hh01/inf/res?name=directory", "--usb-out", str(directory))
    names = [item.get("dispName") for item in
             cbor2.loads(directory.read_bytes())["data"]]
    direct_ram_program_cleared = b"GCRESET" not in names
    if (direct_flash.read_bytes()[PROTECTED] != original[PROTECTED] or
            user_hashes(direct_flash.read_bytes()) != users):
        raise RuntimeError("direct reset control changed protected flash")
    result = {
        "scope": "disposable E-bound GCFIXC emulator fixture; no physical USB",
        "source_sha256": SOURCE_SHA256,
        "program_sha256": built["program_sha256"],
        "durable_checkpoint_guarded": True,
        "reset_request_system_resets": 1,
        "no_key_home": idle_hash == HOME_SHA256,
        "no_key_screen_sha256": idle_hash,
        "enter_home": entered_hash == HOME_SHA256,
        "damaged_checkpoint_refused_without_reset_or_flash_write": True,
        "direct_system_reset_control": {
            "system_resets": 1 if "resets: 1 " in direct_report else 0,
            "home_without_further_keys": direct_home,
            "ram_python_program_cleared": direct_ram_program_cleared,
            "screenshot_sha256": digest(direct_screen.read_bytes()),
            "equivalent_reset_ram": direct_home and direct_ram_program_cleared,
        },
        "user_archive_records_preserved": 13,
        "signed_and_archive_unchanged": True,
        "power_loss_tested": False,
        "evidence_dir": str(output),
    }
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                            encoding="utf-8")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
