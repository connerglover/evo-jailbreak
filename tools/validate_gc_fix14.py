"""Guest-install the guarded GCFIXA replacement on post-GC emulator flash."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_gc_fix14 import ORIGINAL_LAYOUT, build as build_stages
from build_gc_fix_physical14 import PHYSICAL_LAYOUT
from build_gc_home_fix15 import PHYSICAL_ORDER as HOME_RESTORE_LAYOUT
from probe_apps_menu_regression import FIXED_APPS_LIST_SHA256, KEYS as APPS_KEYS
from probe_current_icon_gc import records
from probe_evop_runner import boot, launch
from probe_gc_boot_app import active_payloads
from validate_archive_wrap import KEYS as PYTHON_KEYS, run
from validate_layout_app_installer import INSTALL_SHA256, screenshot_matches


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("post_gc_flash", type=Path)
    parser.add_argument("--physical-order", action="store_true",
                        help="validate the scanned physical record order")
    parser.add_argument("--home-restore15", action="store_true",
                        help="upgrade installed GCFIXA to GCFIXB")
    args = parser.parse_args()
    if args.home_restore15 and args.physical_order:
        parser.error("select one replacement layout")
    layout = (HOME_RESTORE_LAYOUT if args.home_restore15 else
              PHYSICAL_LAYOUT if args.physical_order else ORIGINAL_LAYOUT)
    free_header, old_header = layout.free_header, layout.old_header
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="gc-fix14-", dir=ROOT / ".build"))
    manifest = build_stages(args.post_gc_flash.resolve(), output / "stages", layout)
    flash = output / "working.flash"
    shutil.copyfile(args.post_gc_flash.resolve(), flash)
    original = flash.read_bytes()
    before_active = active_payloads(original)
    checks = []
    start = int(manifest["new_data_vma"], 16)
    for stage in manifest["stages"]:
        index = stage["index"]
        previous = flash.read_bytes()
        sent = output / f"stage-{index}-sent.state"
        run(output / f"stage-{index}-send.txt", str(sender), str(bundle),
            str(flash), stage["program"], "INSTALL", str(sent))
        if (flash.read_bytes()[16 + 0x680000:16 + 0x1000000] !=
                previous[16 + 0x680000:16 + 0x1000000]):
            raise RuntimeError(f"stage {index}: transfer changed Archive")
        screenshot = output / f"stage-{index}.png"
        report = run(output / f"stage-{index}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(sent),
                     "--keys", PYTHON_KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screenshot))
        current = flash.read_bytes()
        if ("resets: 0 " not in report or
                not screenshot_matches(screenshot, INSTALL_SHA256) or
                current[16 + 0x380000:16 + 0x680000] !=
                original[16 + 0x380000:16 + 0x680000]):
            raise RuntimeError(f"stage {index}: Python execution or signed image changed")
        changed = [at for at in range(0x680000, 0x1000000)
                   if previous[16 + at] != current[16 + at]]
        if index < 4:
            expected_start, expected_end = start + index * 1024, start + (index + 1) * 1024
            if not changed or any(not expected_start <= at < expected_end for at in changed):
                raise RuntimeError(f"stage {index}: changed bytes outside data block")
        elif index == 4:
            if changed != [old_header + 4] or current[16 + old_header + 4] != 0:
                raise RuntimeError("retirement changed more than the old status byte")
            # A reset before the final header should return to stock Home.
            intermediate = output / "intermediate.flash"
            shutil.copyfile(flash, intermediate)
            intermediate_report = run(output / "intermediate-home.txt", str(cli),
                                      "run", str(bundle), "--flash-file",
                                      str(intermediate), "--max-cycles", "700000000",
                                      "--screenshot", str(output / "intermediate-home.png"))
            if ("resets: 0 " not in intermediate_report or
                    "stop: cycle-limit" not in intermediate_report):
                raise RuntimeError("intermediate retired-hook state did not boot")
        elif index == 5:
            if not changed or any(not free_header + 4 <= at < free_header + 44
                                  for at in changed):
                raise RuntimeError("header tail changed bytes outside its span")
            intermediate = output / "intermediate-tail.flash"
            shutil.copyfile(flash, intermediate)
            tail_report = run(output / "intermediate-tail.txt", str(cli), "run",
                              str(bundle), "--flash-file", str(intermediate),
                              "--max-cycles", "700000000",
                              "--screenshot", str(output / "intermediate-tail.png"))
            if "resets: 0 " not in tail_report or "stop: cycle-limit" not in tail_report:
                raise RuntimeError("header-tail state did not boot")
        elif changed != list(range(free_header, free_header + 4)):
            raise RuntimeError("final activation changed more than the magic word")
        checks.append({"stage": index, "changed_bytes": len(changed),
                       "guest_resets": 0})
    installed = flash.read_bytes()
    current_records = records(installed)
    lower = records(original).get("E?D?S")
    if lower is not None:
        lower_start = lower["data"]
        lower_end = lower["header"] + 44
        if (installed[16 + lower_start:16 + lower_end] !=
                original[16 + lower_start:16 + lower_end]):
            raise RuntimeError("installation changed the lower AppVar record")
    if (current_records[layout.old_name]["status"] != 0 or
            current_records[layout.new_name]["status"] != 255 or
            sum(active_payloads(installed).values()) !=
            sum(before_active.values())):
        raise RuntimeError("final record statuses or active count are wrong")
    cold = boot(output, "cold-home", cli, bundle, flash)
    launch(output, "evocolor", cli, bundle, flash, cold,
           "down down down down enter wait=300")
    apps_flash = output / "apps.flash"
    shutil.copyfile(flash, apps_flash)
    apps_screen = output / "apps.png"
    apps = run(output / "apps.txt", str(cli), "run", str(bundle),
               "--flash-file", str(apps_flash), "--load-state", str(cold),
               "--keys", APPS_KEYS, "--max-cycles", "2200000000",
               "--screenshot", str(apps_screen))
    if ("resets: 0 " not in apps or
            hashlib.sha256(apps_screen.read_bytes()).hexdigest() !=
            FIXED_APPS_LIST_SHA256):
        raise RuntimeError("replacement Apps list did not open")
    result = {"stages": checks,
              "intermediate_retired_hook_state_booted": True,
              "intermediate_header_tail_state_booted": True,
              "final_cold_boot_and_app_launch": True,
              "final_apps_list_without_reset": True,
              "active_record_count": sum(active_payloads(installed).values()),
              "signed_images_preserved": True,
              "lower_appvar_preserved": lower is not None,
              "scope": ("guest GCFIXB installation on physical-order emulator flash"
                        if args.home_restore15 else
                        "guest installation on reordered post-GC emulator flash"
                        if args.physical_order else
                        "guest installation on reconstructed post-GC emulator flash"),
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
