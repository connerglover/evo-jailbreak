"""Guest-check a GCFIXC reset guard without changing Archive or requesting reset."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_dynamic_gc_reset import build
from build_segmented_app_installer import fnv1a
from validate_archive_wrap import KEYS, run

COMPLETE_SCREEN = "2f19464a9dac25ec9d8b1c2cd9e984b125fdf70f2577b8a8e06b25d95dfad2b7"
REFUSAL_SCREEN = "c251d26d5f8b9e3fe045707bc507bdcde4821680307d890b8fc6bb7f53a66b8f"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("completed_flash", type=Path)
    args = parser.parse_args()
    source = args.completed_flash.read_bytes()
    index = json.loads((args.completed_flash.parent / "package-manifest.json").read_text(
        encoding="utf-8"))
    found = {item.name: item for item in entries(source)
             if item.name in ("GCFIXB", "EVCKPA", "GCFIXC")}
    if set(found) != {"GCFIXB", "EVCKPA", "GCFIXC"} or \
            (found["GCFIXB"].status, found["EVCKPA"].status,
             found["GCFIXC"].status) != (0, 255, 255):
        raise RuntimeError("source is not the completed GCFIXC layout")
    old = found["GCFIXB"]
    new = found["GCFIXC"]
    output = Path(tempfile.mkdtemp(prefix="dynamic-gc-reset-guard-", dir=ROOT / ".build"))
    program = output / "DYRSCHK.py"
    info = build(program,
                 checkpoint_manifest=bytes.fromhex(index["manifest_sha256"]),
                 old_retired_fnv=fnv1a(source[16 + old.data:16 + old.header + 44]),
                 new_record_fnv=fnv1a(source[16 + new.data:16 + new.header + 44]),
                 module_only=False, no_reset=True)
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    protected = slice(16 + 0x380000, 16 + 0x1000000)
    screens = {}
    for label, target, offset in (
        ("complete", None, None),
        ("changed_checkpoint", "EVCKPA", 32),
        ("changed_new", "GCFIXC", 6100),
        ("changed_old", "GCFIXB", 80),
    ):
        flash = output / f"{label}.flash"
        variant = bytearray(source)
        if target:
            variant[16 + found[target].data + offset] ^= 1
        flash.write_bytes(variant)
        before = flash.read_bytes()
        sent = output / f"{label}.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
            str(program), "DYRSCHK", str(sent))
        if flash.read_bytes()[protected] != before[protected]:
            raise RuntimeError(f"{label}: transfer changed protected flash")
        screen = output / f"{label}.png"
        report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(sent),
                     "--keys", KEYS, "--max-cycles", "800000000",
                     "--screenshot", str(screen))
        if "resets: 0 " not in report or flash.read_bytes()[protected] != before[protected]:
            raise RuntimeError(f"{label}: guard reset or changed Archive/signed images")
        screens[label] = hashlib.sha256(screen.read_bytes()).hexdigest()
    if (screens["complete"] != COMPLETE_SCREEN or
            any(screens[name] != REFUSAL_SCREEN for name in screens
                if name != "complete")):
        raise RuntimeError("guard did not distinguish intact and damaged records")
    result = {"guarded_no_reset_payload": info,
              "cases": screens,
              "archive_and_signed_images_unchanged": True,
              "scope": "disposable emulator only; no hardware reset request",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
