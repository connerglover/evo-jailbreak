"""GarbageCollect an emulator-only GCFIXC boot-selector fixture."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile

from audit_launcher_registry import ROOT, audit
from build_checkpoint_append_probe import FIXTURE_MANIFEST
from archive_checkpoint_scan import entries, python_source, select
from dynamic_gc_package_manifest import verify_index
from probe_apps_menu_regression import FIXED_APPS_LIST_SHA256, KEYS as APPS_KEYS
from probe_evop_runner import boot, launch
from probe_gc_boot_app import active_payloads
from probe_launcher_capacity import read_ram
from validate_archive_wrap import run
from validate_layout_app_installer import EVO_COLOR_SHA256
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256
from validate_unsigned_archive_app import SMARTPAD_OPEN_SHA256


EXPECTED_TAG = ((0x1000000 | (23 << 8) | 7) << 1) | 1


def verify_archived_modules(flash: bytes, artifacts: dict[str, str]) -> None:
    records = entries(flash)
    for name, expected in artifacts.items():
        found = [item for item in records
                 if item.name == name and item.status == 255 and item.type_id == 17]
        if (len(found) != 1 or
                hashlib.sha256(python_source(flash, found[0])).hexdigest() != expected):
            raise RuntimeError(f"archived package module {name} differs")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_flash", type=Path)
    parser.add_argument("--package-manifest", type=Path,
                        help="verify and select a package-derived checkpoint")
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="checkpoint-boot-gc-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(args.source_flash.resolve(), flash)
    before = flash.read_bytes()
    package = (verify_index(args.package_manifest, before, allow_retired=True)
               if args.package_manifest else None)
    manifest = (bytes.fromhex(package["manifest_sha256"])
                if package else FIXTURE_MANIFEST)
    if package:
        verify_archived_modules(before, package["artifacts_sha256"])
    prior = [item for item in entries(before)
             if item.length == 6144 and
             before[16 + item.data + 20:16 + item.data + 28] == b"GCFIXC\0\0"]
    chosen = select(before, manifest)
    if (len(prior) != 1 or prior[0].status != 255 or
            chosen is None or (chosen.next_stage, chosen.sequence) != (7, 23)):
        raise RuntimeError("source is not the checkpoint boot fixture")
    cold = boot(output, "before-home", cli, bundle, flash)
    menu = output / "gc-menu.state"
    menu_screen = output / "gc-menu.png"
    menu_report = run(output / "gc-menu.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(cold),
                      "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
                      "--max-cycles", "2400000000", "--save-state", str(menu),
                      "--screenshot", str(menu_screen))
    if ("resets: 0 " not in menu_report or
            hashlib.sha256(menu_screen.read_bytes()).hexdigest() != GC_MENU_SHA256):
        raise RuntimeError("GarbageCollect confirmation did not open")
    done = output / "gc-done.state"
    done_screen = output / "gc-done.png"
    done_report = run(output / "gc-done.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(menu),
                      "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
                      "--save-state", str(done), "--screenshot", str(done_screen))
    after = flash.read_bytes()
    if package:
        verify_archived_modules(after, package["artifacts_sha256"])
    chosen_after = select(after, manifest)
    if ("resets: 0 " not in done_report or
            hashlib.sha256(done_screen.read_bytes()).hexdigest() != GC_DONE_SHA256 or
            after[16 + 0x380000:16 + 0x680000] !=
            before[16 + 0x380000:16 + 0x680000] or
            active_payloads(after) != active_payloads(before) or
            chosen_after is None or
            (chosen_after.next_stage, chosen_after.sequence) != (7, 23)):
        raise RuntimeError("GC changed signed images, active records, or checkpoint")
    home = boot(output, "after-home", cli, bundle, flash)
    ram = read_ram(cli, bundle, flash, home,
                   {"checkpoint": (0x20140658, 4)})
    boot_value = struct.unpack("<I", ram["checkpoint"])[0]
    if boot_value != EXPECTED_TAG:
        raise RuntimeError(f"boot result after GC is {boot_value:#x}")
    launch(output, "evocolor", cli, bundle, flash, home,
           "down down down down enter wait=300")
    launch(output, "smartpad", cli, bundle, flash, home,
           "down down down right right enter wait=300")
    if (hashlib.sha256((output / "evocolor.png").read_bytes()).hexdigest() !=
            EVO_COLOR_SHA256 or
            hashlib.sha256((output / "smartpad.png").read_bytes()).hexdigest() !=
            SMARTPAD_OPEN_SHA256):
        raise RuntimeError("Apps did not launch after GC")
    apps_flash = output / "apps.flash"
    shutil.copyfile(flash, apps_flash)
    apps_screen = output / "apps.png"
    apps_report = run(output / "apps.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(apps_flash), "--load-state", str(home),
                      "--keys", APPS_KEYS, "--max-cycles", "2200000000",
                      "--screenshot", str(apps_screen))
    if ("resets: 0 " not in apps_report or
            hashlib.sha256(apps_screen.read_bytes()).hexdigest() !=
            FIXED_APPS_LIST_SHA256):
        raise RuntimeError("Apps list failed after GC")
    summary = {"guest_gc_no_reset": True,
               "checkpoint_manifest_sha256": manifest.hex(),
               "signed_images_and_active_payloads_preserved": True,
               "checkpoint_selected_after_gc": (7, 23),
               "boot_result_after_gc": f"0x{boot_value:08x}",
               "cold_boot_both_apps_and_apps_list": True,
               "scope": "disposable emulator GCFIXC record; source provenance is separate",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
