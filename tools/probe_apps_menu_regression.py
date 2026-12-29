"""Compare Apps-list behavior across stock and unsigned-App emulator images.

This reproduces the owner's RAM-clear report using the guest's own Memory
Management menu. No calculator hardware is accessed or modified.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from probe_current_icon_gc import SOURCE
from validate_archive_wrap import run
from validate_layout_app_installer import RAM_CLEARED_SHA256


APPS_LIST_SHA256 = "ab9df5df1b8071be7edc406f8bc7d5a1787371c06d0826bbf285a249039164d9"
FIXED_APPS_LIST_SHA256 = "6f9f058be2eb27047b6f5a6ec8434b7add6e65860877c7c1f204ad7bd7b1bcc9"
KEYS = ("wait=2500 2nd toggle wait=500 2 wait=300 "
        + "down " * 9 + "enter wait=500")
CASES = (
    ("stock", None, 0, APPS_LIST_SHA256),
    ("smartpad_only", ROOT / ".build/hardware-layout-candidate-zexduy84/working.flash",
     0, APPS_LIST_SHA256),
    ("evocolor_only", ROOT / ".build/hardware-layout-candidate-io0sar44/working.flash",
     1, RAM_CLEARED_SHA256),
    ("two_apps_before_icon", ROOT / ".build/stacked-original-app-g8bzh95o/working.flash",
     1, RAM_CLEARED_SHA256),
    ("current_icon", SOURCE, 1, RAM_CLEARED_SHA256),
    ("gc_migrated", ROOT / ".build/gc-upgrade16-validator-8l21ty8q/working.flash",
     1, RAM_CLEARED_SHA256),
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixed-flash", type=Path,
                        help="guest-installed GC SDK flash with the App information fix")
    parser.add_argument("--post-gc-flash", type=Path,
                        help="guest-compacted GC SDK flash with the App information fix")
    parser.add_argument("--only-fixed", action="store_true",
                        help="skip stock and older regression controls")
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="apps-menu-regression-", dir=ROOT / ".build"))
    results = {}
    cases = () if args.only_fixed else CASES
    if args.fixed_flash:
        cases += (("fixed_gc_sdk", args.fixed_flash.resolve(), 0,
                   FIXED_APPS_LIST_SHA256),)
    if args.post_gc_flash:
        cases += (("fixed_after_gc", args.post_gc_flash.resolve(), 0,
                   FIXED_APPS_LIST_SHA256),)
    if not cases:
        parser.error("--only-fixed requires --fixed-flash or --post-gc-flash")
    for label, source, expected_resets, expected_screen in cases:
        flash = output / f"{label}.flash"
        if source is None:
            run(output / f"{label}-provision.txt", str(cli), "provision",
                str(bundle), "--flash-file", str(flash))
        else:
            if not source.is_file():
                raise RuntimeError(f"missing emulator fixture: {source}")
            shutil.copyfile(source, flash)
        before = flash.read_bytes()
        screen = output / f"{label}.png"
        report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--keys", KEYS,
                     "--max-cycles", "2200000000", "--screenshot", str(screen))
        after = flash.read_bytes()
        screen_hash = hashlib.sha256(screen.read_bytes()).hexdigest()
        archive_unchanged = (after[16 + 0x680000:16 + 0x1000000] ==
                             before[16 + 0x680000:16 + 0x1000000])
        signed_unchanged = (after[16 + 0x380000:16 + 0x680000] ==
                            before[16 + 0x380000:16 + 0x680000])
        if (f"resets: {expected_resets} " not in report or
                screen_hash != expected_screen or
                not archive_unchanged or not signed_unchanged):
            raise RuntimeError(f"{label}: unexpected Apps-list result")
        results[label] = {"guest_resets": expected_resets,
                          "screen_sha256": screen_hash,
                          "archive_unchanged": True,
                          "signed_images_unchanged": True}
    summary = {"cases": results,
               "scope": "disposable emulator fixtures; hardware report is separate",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
