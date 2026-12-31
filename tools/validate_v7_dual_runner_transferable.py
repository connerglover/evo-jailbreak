"""Check both callbacks and later-module refusal on a guest-installed dual hook."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from probe_launcher_capacity import read_ram
from validate_archive_wrap import HOME_SHA256, run
from validate_v7_transferable_early_hook import SOURCE


BUILD = ROOT / ".build/v7-dual-runner-g10y99y5"
SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def user_hashes(image: bytes, excluded: set[str]) -> set[tuple[str, str]]:
    return {(e.name, digest(image[16 + e.data:16 + e.header + 44]))
            for e in entries(image) if e.status == 255 and e.name not in excluded}


def main() -> None:
    info = json.loads((BUILD / "capacity.json").read_text(encoding="utf-8"))
    gd00 = json.loads((BUILD / "summary.json").read_text(encoding="utf-8"))
    install = json.loads((BUILD / "guest-install.txt").read_text(encoding="utf-8"))
    source_path = Path(install["output"]) / "working.flash"
    source = source_path.read_bytes()
    hook = [e for e in entries(source) if e.name == "GCFIXD" and e.status == 255]
    if (not info["all_module_gate"] or not gd00["guest_installed_record"] or
            gd00["GD00_first_Home_marker"] != "0x55" or len(entries(source)) != 15 or
            len(hook) != 1 or hook[0].length != 12288 or
            digest(source[16 + hook[0].data:16 + hook[0].header]) !=
            info["hook_data_sha256"]):
        raise RuntimeError("pinned guest-installed gated dual fixture changed")
    stage_bundle = BUILD / "rebound/package/bundle"
    manifest = json.loads((stage_bundle / "manifest.json").read_text(encoding="utf-8"))
    output = Path(tempfile.mkdtemp(prefix="v7-dual-transferable-", dir=ROOT / ".build"))
    positive = subprocess.run(
        ("python", str(ROOT / "tools/validate_guest_resident_bundle.py"),
         str(source_path), str(stage_bundle)), cwd=ROOT,
        capture_output=True, text=True, timeout=900)
    (output / "positive-guest.txt").write_text(positive.stdout + positive.stderr)
    if positive.returncode:
        raise RuntimeError("guest GCFIXC activation failed; see positive-guest.txt")
    positive_result = json.loads(positive.stdout)
    final = (Path(positive_result["output"]) / "working.flash").read_bytes()
    prior = SOURCE.read_bytes()
    if (final[SIGNED] != prior[SIGNED] or
            user_hashes(final, {"GCFIXC", "EVSA", "EVSB", "EVSC", "EVSD", "EVCKPA"}) !=
            user_hashes(prior, {"GCFIXB"})):
        raise RuntimeError("positive follow-up changed signed images or original users")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    damaged_flash = output / "damaged-EVSB.flash"
    shutil.copyfile(source_path, damaged_flash)
    for module in manifest["modules"]:
        name = module["name"]
        program = Path(module["file"])
        if name == "EVSB":
            damaged = bytearray(program.read_bytes())
            at = damaged.index(b"PAYLOAD = b'\\x") + len(b"PAYLOAD = b'\\x")
            damaged[at] = ord("f") if damaged[at] != ord("f") else ord("e")
            program = output / "EVSB-damaged.py"
            program.write_bytes(damaged)
        run(output / f"send-{name}.txt", str(sender), str(bundle),
            str(damaged_flash), str(program), name,
            str(output / f"send-{name}.state"), "--archive")
    checkpoint = Path(positive_result["output"]) / "EVCKPA.py"
    run(output / "send-EVCKPA.txt", str(sender), str(bundle),
        str(damaged_flash), str(checkpoint), "EVCKPA",
        str(output / "send-EVCKPA.state"), "--archive")
    before = damaged_flash.read_bytes()
    free = entries(before)[-1].data - 44
    target = slice(16 + free - 6144, 16 + free + 44)
    if before[target] != b"\xff" * 6188:
        raise RuntimeError("negative GCFIXC target was occupied before callback")
    state, screen = output / "damaged.state", output / "damaged.png"
    report = run(output / "damaged.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(damaged_flash), "--keys", "wait=300",
                 "--max-cycles", "3000000000", "--save-state", str(state),
                 "--screenshot", str(screen))
    after = damaged_flash.read_bytes()
    marker = int.from_bytes(read_ram(cli, bundle, damaged_flash, state,
                                     {"marker": (0x2014065c, 4)})["marker"], "little")
    if (marker != 107 or "resets: 0 " not in report or
            digest(screen.read_bytes()) != HOME_SHA256 or
            after[target] != b"\xff" * 6188 or after[SIGNED] != before[SIGNED] or
            user_hashes(after, set()) != user_hashes(before, set()) or
            any(e.name == "GCFIXC" and e.status == 255 for e in entries(after))):
        raise RuntimeError(f"damaged later module did not stop before write: {marker:#x}")
    result = {"source_build": str(BUILD),
              "hook_data_sha256": info["hook_data_sha256"],
              "guest_installed_without_host_patch": True,
              "GD00_first_Home_marker": gd00["GD00_first_Home_marker"],
              "GCFIXC_active": positive_result["active_GCFIXC"],
              "GCFIXD_retired": positive_result["retired_old_records"] == 1,
              "damaged_EVSB_marker": f"0x{marker:02x}",
              "damaged_EVSB_zero_target_writes": True,
              "signed_and_prior_user_archive_preserved": True,
              "scope": "disposable guest; 45 host-driven bootstrap stages, no physical package",
              "evidence_dir": str(output),
              "positive_guest_evidence_dir": positive_result["output"]}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
