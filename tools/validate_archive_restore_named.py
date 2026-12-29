"""Validate name-based Archive-to-RAM restore on disposable emulator layouts."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries, select
from audit_launcher_registry import ROOT, audit
from build import bytes_literal, compile_payload
from build_checkpoint_append_probe import FIXTURE_MANIFEST
from probe_launcher_capacity import read_ram
from validate_archive_wrap import KEYS, run


SOURCES = {
    "one": ROOT / ".build/archived-import-v6yprh58/working.flash",
    "two": ROOT / ".build/restore-named-two-before.flash",
    "hook": ROOT / ".build/restore-named-hook-before.flash",
}
SCREEN_SHA256 = {
    "one": "330f02e5e8dfc7f783bc489638d663569e24b280535703ee260efdb856590c5d",
    "two": "330f02e5e8dfc7f783bc489638d663569e24b280535703ee260efdb856590c5d",
    "hook": "330f02e5e8dfc7f783bc489638d663569e24b280535703ee260efdb856590c5d",
    "wrong_name": "204a6d976dd4c311a10ccbc1c551c209bea9594ea3ce68363e5f521ac3d3943e",
    "wrong_os": "aae9903183d8d82ff49d2c528a24a3efbbf3e4b3bc756932203ed86cc103abbb",
    "already_retired": "204a6d976dd4c311a10ccbc1c551c209bea9594ea3ce68363e5f521ac3d3943e",
}


def program(output: Path, label: str, defines: tuple[str, ...]) -> Path:
    payload, _ = compile_payload(ROOT / "payload/archive_restore_named.c",
                                 output / f"native-{label}", defines)
    loader = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    path = output / f"{label}.py"
    path.write_text("# Disposable emulator restore probe.\n" +
                    loader.replace("__PAYLOAD_BYTES__", bytes_literal(payload)),
                    encoding="ascii")
    return path


def ram_has_evmod(cli: Path, bundle: Path, flash: Path, state: Path) -> bool:
    base, count = 0x20100000, 0x800
    chunks = read_ram(cli, bundle, flash, state,
                      {str(at): (base + at * 0x100, 0x100)
                       for at in range(count)})
    ram = b"".join(chunks[str(at)] for at in range(count))
    return b"EVMOD\x00\x0c\x00\x00\x02VALUE = 42\r\n" in ram


def trial(output: Path, label: str, source: bytes, script: Path,
          should_restore: bool) -> tuple[dict, bytes]:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    matched = [item for item in entries(source)
               if item.name == "EVMOD" and item.length == 43]
    if len(matched) != 1:
        raise RuntimeError(f"{label}: missing unique EVMOD record")
    status_address = matched[0].header + 4
    flash = output / f"{label}.flash"
    flash.write_bytes(source)
    sent = output / f"{label}-sent.state"
    run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
        str(script), "RESTNAME", str(sent))
    before = flash.read_bytes()
    if before[16 + 0x380000:16 + 0x1000000] != \
            source[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError(f"{label}: RAM transfer changed flash")
    state = output / f"{label}.state"
    screen = output / f"{label}.png"
    report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "1200000000",
                 "--save-state", str(state), "--screenshot", str(screen))
    after = flash.read_bytes()
    screenshot_sha256 = hashlib.sha256(screen.read_bytes()).hexdigest()
    changes = [at for at in range(0x380000, 0x1000000)
               if before[16 + at] != after[16 + at]]
    expected = [status_address] if should_restore else []
    ram_present = ram_has_evmod(cli, bundle, flash, state)
    if ("resets: 0 " not in report or changes != expected or
            ram_present != should_restore or
            screenshot_sha256 != SCREEN_SHA256[label] or
            (should_restore and after[16 + status_address] != 0)):
        raise RuntimeError(f"{label}: restore or refusal changed: {changes}")
    if label == "hook" and (
            select(after, FIXTURE_MANIFEST) is None or
            (select(after, FIXTURE_MANIFEST).next_stage,
             select(after, FIXTURE_MANIFEST).sequence) != (7, 23)):
        raise RuntimeError("hook checkpoint changed after restore")
    return {"archive_status_address": f"0x{status_address:08x}",
            "changed_addresses": [f"0x{at:08x}" for at in changes],
            "ram_program_present": ram_present,
            "screen_sha256": screenshot_sha256,
            "guest_resets": 0}, after


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="archive-restore-named-",
                                   dir=ROOT / ".build"))
    normal = program(output, "normal", ())
    wrong_name = program(output, "wrong-name", ("EVO_NAME_WORD0=0u",))
    wrong_os = program(output, "wrong-os", ("EVO_EXPECT_OS_WORD=0u",))
    cases = {}
    retired = None
    for label, path in SOURCES.items():
        case, after = trial(output, label, path.read_bytes(), normal, True)
        cases[label] = case
        if label == "one":
            retired = after
    assert retired is not None
    cases["wrong_name"], _ = trial(output, "wrong_name",
                                   SOURCES["two"].read_bytes(),
                                   wrong_name, False)
    cases["wrong_os"], _ = trial(output, "wrong_os",
                                 SOURCES["one"].read_bytes(),
                                 wrong_os, False)
    cases["already_retired"], _ = trial(output, "already_retired",
                                        retired, normal, False)
    summary = {"cases": cases,
               "scope": "disposable emulator; name lookup and OS move are not hardware validated",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
