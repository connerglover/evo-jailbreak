"""Check GCFIXA stages refuse stale or out-of-order emulator layouts."""

from __future__ import annotations

import hashlib
import argparse
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT, audit
from build_gc_fix14 import ORIGINAL_LAYOUT
from build_gc_fix_physical14 import PHYSICAL_LAYOUT
from build_gc_home_fix15 import PHYSICAL_ORDER as HOME_RESTORE_LAYOUT
from build_gc_fix14 import build as build_stages
from validate_archive_wrap import KEYS, run


def trial(output: Path, label: str, source: bytes, stage: str,
          stage_dir: Path) -> dict:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    flash = output / f"{label}.flash"
    flash.write_bytes(source)
    sent = output / f"{label}-sent.state"
    run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
        str(stage_dir / f"{stage}.py"), "INSTALL", str(sent))
    before = flash.read_bytes()
    if before[16 + 0x380000:16 + 0x1000000] != source[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError(f"{label}: transfer changed flash")
    screen = output / f"{label}.png"
    report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--screenshot", str(screen))
    after = flash.read_bytes()
    if ("resets: 0 " not in report or
            before[16 + 0x380000:16 + 0x1000000] !=
            after[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError(f"{label}: stale stage reset or changed flash")
    return {"stage": stage, "guest_resets": 0,
            "flash_changes": 0,
            "screen_sha256": hashlib.sha256(screen.read_bytes()).hexdigest()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--physical-order", action="store_true")
    parser.add_argument("--home-restore15", action="store_true")
    args = parser.parse_args()
    if args.physical_order and args.home_restore15:
        parser.error("select one replacement layout")
    layout = (HOME_RESTORE_LAYOUT if args.home_restore15 else
              PHYSICAL_LAYOUT if args.physical_order else ORIGINAL_LAYOUT)
    free_header, old_header = layout.free_header, layout.old_header
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="gc-fix14-guards-", dir=ROOT / ".build"))
    source_path = ROOT / (
        ".build/gc-fix14-q4ma8xm4/working.flash" if args.home_restore15 else
        ".build/post-gc-order-hypothesis/working.flash" if args.physical_order else
        ".build/post-gc-fixture-yo5u8tz5/working.flash")
    source = source_path.read_bytes()
    stage_dir = (output / "stages" if args.home_restore15 else
                 ROOT / ".build/gc-fix14-physical-candidate"
                 if args.physical_order else ROOT / "deliver/GcFix14")
    if args.home_restore15:
        build_stages(source_path, stage_dir, layout)
    stage_names = ("stage-00-data", "stage-01-data", "stage-02-data",
                   "stage-03-data", "stage-04-retire", "stage-05-header-tail",
                   "stage-06-header-magic") if args.physical_order or args.home_restore15 else (
                   "GF0", "GF1", "GF2", "GF3", "GFR", "GFT", "GFH")
    occupied = bytearray(source)
    occupied[16 + free_header - 4096] = 0
    old_data_changed = bytearray(source)
    old_data_changed[16 + old_header - 4096 + 3000] = 0
    retired = bytearray(source)
    retired[16 + old_header + 4] = 0
    cases = {
        "occupied_target": (bytes(occupied), stage_names[0]),
        "old_record_changed": (bytes(old_data_changed), stage_names[0]),
        "data_out_of_order": (source, stage_names[1]),
        "retire_before_data": (source, stage_names[4]),
        "tail_before_retirement": (source, stage_names[5]),
        "magic_before_tail": (bytes(retired), stage_names[6]),
    }
    if args.physical_order:
        wrong_order = (ROOT / ".build/post-gc-fixture-7qagsecs/working.flash").read_bytes()
        upper_changed = bytearray(source)
        upper_changed[16 + 0x00FC41B8 + 4] = 0
        cases["old_record_order"] = (wrong_order, stage_names[0])
        cases["upper_header_changed"] = (bytes(upper_changed), stage_names[0])
    result = {label: trial(output, label, fixture, stage, stage_dir)
              for label, (fixture, stage) in cases.items()}
    summary = {"cases": result, "scope": "disposable emulator flash only",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
