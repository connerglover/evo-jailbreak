"""Exercise GCFIXC stage guards on disposable emulator flash copies."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT, audit
from build_checkpoint_append_probe import FIXTURE_MANIFEST
from build_gc_boot_record import build as build_record
from build_gc_checkpoint_upgrade import (
    FREE_HEADER, NEW_LENGTH, OLD_HEADER, build,
)
from validate_archive_wrap import KEYS, run
from validate_gc_fix14_guards import trial
from validate_layout_app_installer import INSTALL_SHA256, screenshot_matches


def main() -> None:
    source_path = ROOT / ".build/checkpoint-gcfixb-cbohux91/working.flash"
    source = source_path.read_bytes()
    output = Path(tempfile.mkdtemp(prefix="gc-checkpoint-guards-", dir=ROOT / ".build"))
    stage_dir = output / "stages"
    manifest = build(source_path, stage_dir)
    data, _, _ = build_record(output / "record", runner=True,
                              restore_15=True,
                              checkpoint_manifest=FIXTURE_MANIFEST)
    data = bytearray(data)
    data[20:28] = b"GCFIXC\0\0"
    start = FREE_HEADER - NEW_LENGTH
    ready = bytearray(source)
    ready[16 + start:16 + start + NEW_LENGTH] = data

    occupied = bytearray(source)
    occupied[16 + start] = 0
    changed_old = bytearray(source)
    changed_old[16 + OLD_HEADER - 4096 + 3000] ^= 1
    changed_checkpoint = bytearray(ready)
    changed_checkpoint[16 + FREE_HEADER + 44 + 30] ^= 1
    cases = {
        "occupied_target": (bytes(occupied), "stage-00-data"),
        "old_hook_changed": (bytes(changed_old), "stage-00-data"),
        "data_out_of_order": (source, "stage-01-data"),
        "retire_before_data": (source, "retire"),
        "retire_if_checkpoint_changed": (bytes(changed_checkpoint), "retire"),
        "tail_before_retire": (bytes(ready), "stage-25-header-tail"),
    }
    results = {label: trial(output, label, image, stage, stage_dir)
               for label, (image, stage) in cases.items()}

    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    flash = output / "ready-retire.flash"
    flash.write_bytes(ready)
    sent = output / "ready-retire-sent.state"
    program = stage_dir / "retire.py"
    if hashlib.sha256(program.read_bytes()).hexdigest() != \
            manifest["stages"][24]["program_sha256"]:
        raise RuntimeError("retire program hash changed")
    run(output / "ready-retire-send.txt", str(sender), str(bundle),
        str(flash), str(program), "INSTALL", str(sent))
    before = flash.read_bytes()
    if before[16 + 0x380000:16 + 0x1000000] != \
            ready[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError("retire transfer changed flash")
    screen = output / "ready-retire.png"
    report = run(output / "ready-retire.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--screenshot", str(screen))
    after = flash.read_bytes()
    index = 16 + OLD_HEADER + 4
    if ("resets: 0 " not in report or
            not screenshot_matches(screen, INSTALL_SHA256) or
            before[index] != 255 or after[index] != 0 or
            before[16 + 0x380000:index] != after[16 + 0x380000:index] or
            before[index + 1:16 + 0x1000000] !=
            after[index + 1:16 + 0x1000000]):
        raise RuntimeError("guarded retire did not change exactly one status byte")
    results["ready_retire"] = {"stage": "retire", "guest_resets": 0,
                                "changed_status_bytes": 1}
    summary = {"cases": results, "scope": "disposable emulator flash only",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
