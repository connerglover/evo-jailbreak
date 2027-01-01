"""Emulator-only EVIC icon scan after GarbageCollect with over 64 records."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries, python_source
from audit_launcher_registry import ROOT, audit
from evop_home_evic import convert
from probe_apps_menu_regression import KEYS as APPS_KEYS, FIXED_APPS_LIST_SHA256
from probe_launcher_capacity import read_ram
from validate_evop_home_evic_scan_capacity import expanded, sha
from validate_evop_home18_evic_guest import check_art
from validate_evop_home18_persistent_guest import assert_dispatch, assert_home, guest_run
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256
from validate_resident_stage_gc import active_hashes
from validate_combined_journal_two_stage_resume_guest import SIGNED


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path,
                        help="completed validate_evop_home_runtime_guest.py directory")
    args = parser.parse_args()
    source = (args.fixture.resolve() / "working.flash").read_bytes()
    icons = [row for row in entries(source) if row.status == 255 and
             row.name in ("CTICON", "GPICON")]
    if len(icons) != 2:
        raise RuntimeError("source lacks exact active icon pair")
    assets = tuple(convert(python_source(source, next(
        row for row in icons if row.name == name)))[:2]
        for name in ("CTICON", "GPICON"))
    fallback = tuple(convert((args.fixture.resolve() / "fallback" / f"{name}.py").read_bytes())[:2]
                     for name in ("CTICON", "GPICON"))
    if assets == fallback:
        raise RuntimeError("Archive art must differ from compiled fallback")
    image = bytearray(expanded(source, 68))
    retired = next(row for row in entries(image) if row.name == "CAPAA")
    image[16 + retired.header + 4] = 0
    before = bytes(image)
    if (len(entries(before)), sum(row.status == 255 for row in entries(before))) != (68, 67):
        raise RuntimeError("capacity GC fixture record counts differ")
    active = active_hashes(before)
    output = Path(tempfile.mkdtemp(prefix="evop-evic-gc-capacity-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    flash.write_bytes(before)
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    home, _ = guest_run(output, "before-gc", cli, bundle, flash)
    assert_home(cli, bundle, flash, home)
    first_art = check_art(output, "before-gc", cli, bundle, flash, home, 0, assets)
    menu, menu_screen = guest_run(
        output, "gc-menu", cli, bundle, flash, home,
        keys="2nd 0 " + "down " * 94 + "enter enter wait=300", cycles=2400000000)
    if sha(menu_screen.read_bytes()) != GC_MENU_SHA256:
        raise RuntimeError("GC confirmation differs")
    _, done_screen = guest_run(output, "gc-done", cli, bundle, flash, menu,
                               keys="down enter wait=1000", cycles=1000000000)
    compacted = flash.read_bytes()
    if (sha(done_screen.read_bytes()) != GC_DONE_SHA256 or
            len(entries(compacted)) != 67 or
            active_hashes(compacted) != active or
            compacted[SIGNED] != before[SIGNED]):
        raise RuntimeError("GC did not preserve 67 active records and signed images")
    cold, _ = guest_run(output, "after-gc", cli, bundle, flash)
    assert_home(cli, bundle, flash, cold)
    decoded = read_ram(cli, bundle, flash, cold,
                       {"first": (0x20165000, 8), "second": (0x20165800, 8)})
    if any(value != b"\x02\0\x40\0\x40\0\0\0" for value in decoded.values()):
        raise RuntimeError("post-GC Archive icon decoder did not run")
    second_art = check_art(output, "after-gc", cli, bundle, flash, cold, 0, assets)
    programs = assert_dispatch(output, "after-gc", cli, bundle, flash, cold, 0)
    _, apps_screen = guest_run(output, "apps-after-gc", cli, bundle, flash,
                               cold, keys=APPS_KEYS, cycles=2200000000)
    if sha(apps_screen.read_bytes()) != FIXED_APPS_LIST_SHA256:
        raise RuntimeError("post-GC Apps list differs")
    if (active_hashes(flash.read_bytes()) != active or
            flash.read_bytes()[SIGNED] != before[SIGNED]):
        raise RuntimeError("post-GC cold boot changed active records or signed images")
    result = {"scope": "disposable 68-to-67-record EVIC icon GC emulator control",
              "pre_gc_records": 68, "post_gc_active_records": 67,
              "before_gc_art": first_art, "after_gc_art": second_art,
              "post_gc_programs": programs, "post_gc_apps_list": True,
              "active_records_unchanged": True, "signed_unchanged": True,
              "hardware": False, "output": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
