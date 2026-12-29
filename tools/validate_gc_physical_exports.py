"""Exercise GCBOOT with guest-transferred exports from the physical calculator.

Input is the installed disposable emulator flash produced by validate_gc_sdk16
from build_physical_export_fixture. A later physical test remains separate.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_evo_program import build as build_program
from probe_current_icon_gc import records
from probe_evop_runner import boot, launch
from probe_gc_boot_app import active_payloads
from probe_apps_menu_regression import KEYS as APPS_LIST_KEYS
from probe_launcher_capacity import read_ram
from validate_archive_wrap import HOME_SHA256, run
from validate_layout_app_installer import EVO_COLOR_SHA256
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256


def collect(output: Path, label: str, cli: Path, bundle: Path, flash: Path,
            expected_app_sha256: str, *, starting_state: Path | None = None,
            expected_live_apps_resets: int | None = None) -> dict:
    state = starting_state or boot(output, f"{label}-before-home", cli, bundle, flash)
    menu_screen = output / f"{label}-menu.png"
    menu = run(output / f"{label}-menu.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(state),
               "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
               "--max-cycles", "2400000000",
               "--save-state", str(output / f"{label}-menu.state"),
               "--screenshot", str(menu_screen))
    if ("resets: 0 " not in menu or
            hashlib.sha256(menu_screen.read_bytes()).hexdigest() != GC_MENU_SHA256):
        raise RuntimeError(f"{label}: GC confirmation missing or emulator reset")
    inspected_spans = {"slot": (0x200A75C0, 4),
                       "launcher": (0x20140600, 84),
                       "app_info": (0x20140660, 204),
                       "provider": (0x20140520, 224)}
    before_ram = {name: data.hex() for name, data in
                  read_ram(cli, bundle, flash, output / f"{label}-menu.state",
                           inspected_spans).items()}
    before = flash.read_bytes()
    done_screen = output / f"{label}-done.png"
    done = run(output / f"{label}-done.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state",
               str(output / f"{label}-menu.state"),
               "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
               "--save-state", str(output / f"{label}-done.state"),
               "--screenshot", str(done_screen))
    after = flash.read_bytes()
    if ("resets: 0 " not in done or
            hashlib.sha256(done_screen.read_bytes()).hexdigest() != GC_DONE_SHA256 or
            active_payloads(after) != active_payloads(before) or
            after[16 + 0x380000:16 + 0x680000] !=
            before[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError(f"{label}: GC did not preserve active data and signed images")
    after_ram = {name: data.hex() for name, data in
                 read_ram(cli, bundle, flash, output / f"{label}-done.state",
                          inspected_spans).items()}
    live = launch(output, f"{label}-live-home", cli, bundle, flash,
                  output / f"{label}-done.state", "on wait=300")
    if hashlib.sha256((output / f"{label}-live-home.png").read_bytes()).hexdigest() != HOME_SHA256:
        raise RuntimeError(f"{label}: Home did not return in current RAM session")
    home_ram = {name: data.hex() for name, data in
                read_ram(cli, bundle, flash, output / f"{label}-live-home.state",
                         inspected_spans).items()}
    (output / f"{label}-app-ram.json").write_text(json.dumps({
        "before_gc": before_ram, "after_gc": after_ram,
        "live_home": home_ram}, indent=2) + "\n")
    # Keep the exact flash and RAM state at the point where the owner opened
    # Apps after GC. A cold boot rebuilds the App-info callback and misses a
    # possible live-session failure.
    live_flash = output / f"{label}-live-apps.flash"
    shutil.copyfile(flash, output / f"{label}-pre-apps.flash")
    shutil.copyfile(flash, live_flash)
    live_apps_screen = output / f"{label}-live-apps.png"
    live_apps = run(output / f"{label}-live-apps.txt", str(cli), "run", str(bundle),
                    "--flash-file", str(live_flash), "--load-state",
                    str(output / f"{label}-live-home.state"),
                    "--keys", APPS_LIST_KEYS, "--max-cycles", "2200000000",
                    "--save-state", str(output / f"{label}-live-apps.state"),
                    "--screenshot", str(live_apps_screen))
    live_apps_result = {
        "resets": int(live_apps.split("resets: ", 1)[1].split()[0]),
        "screen_sha256": hashlib.sha256(live_apps_screen.read_bytes()).hexdigest(),
    }
    if (expected_live_apps_resets is not None and
            live_apps_result["resets"] != expected_live_apps_resets):
        raise RuntimeError(f"{label}: live post-GC Apps list reset count "
                           f"{live_apps_result['resets']} != {expected_live_apps_resets}")
    launch(output, f"{label}-live-program", cli, bundle, flash,
           output / f"{label}-live-home.state",
           "down down down down enter wait=300")
    if (hashlib.sha256((output / f"{label}-live-program.png").read_bytes()).hexdigest()
            != expected_app_sha256):
        raise RuntimeError(f"{label}: program did not open in current RAM session")
    cold = boot(output, f"{label}-cold-home", cli, bundle, flash)
    launch(output, f"{label}-program", cli, bundle, flash, cold,
           "down down down down enter wait=300")
    if (hashlib.sha256((output / f"{label}-program.png").read_bytes()).hexdigest()
            != expected_app_sha256):
        raise RuntimeError(f"{label}: transferred EVOP program did not open after GC")
    return {"active_records": sum(active_payloads(after).values()),
            "gc_completed_without_reset": True,
            "active_payloads_and_signed_images_preserved": True,
            "home_and_program_in_same_ram_session": True,
            "cold_boot_and_transferred_program_launch": True,
            "live_post_gc_apps_list": live_apps_result}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installed_flash", type=Path)
    parser.add_argument("--expected-live-apps-resets", type=int, choices=(0, 1))
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="gc-physical-exports-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(args.installed_flash.resolve(), flash)
    carrier = output / "COLTOG.py"
    build_program(ROOT / "sdk/examples/color_toggle.c",
                  output / "color_toggle.evop", carrier)
    run(output / "send-program.txt", str(sender), str(bundle), str(flash),
        str(carrier), "COLTOG", str(output / "sent.state"), "--archive")
    program_home = boot(output, "program-before-home", cli, bundle, flash)
    program_screen = launch(output, "program-before", cli, bundle, flash,
                            program_home, "down down down down enter wait=300")
    if (program_screen.getpixel((10, 10)) != (0, 0, 165) or
            program_screen.getpixel((150, 80)) != (0, 255, 255)):
        raise RuntimeError("transferred EVOP program did not run before GC")
    program_hash = hashlib.sha256((output / "program-before.png").read_bytes()).hexdigest()
    first = collect(output, "first", cli, bundle, flash, program_hash,
                    expected_live_apps_resets=args.expected_live_apps_resets)
    # The first GC removes the three retired fixed-address hooks. Delete one
    # exported image through guest USB to force a second compaction.
    before_delete = flash.read_bytes()
    if before_delete[16 + 0x00FFFFD4:16 + 0x00FFFFD9] != b"2TE#\xff":
        raise RuntimeError("Image1 is no longer the first active header")
    run(output / "delete-image1.txt", str(sender), str(bundle), str(flash),
        str(ROOT / ".build/hardware-archive-export-2026-12-28/Image1.8ca2"),
        "UNUSED", str(output / "image1-deleted.state"), "--delete-native")
    after_delete = flash.read_bytes()
    changed = [at for at in range(0x680000, 0x1000000)
               if before_delete[16 + at] != after_delete[16 + at]]
    if changed != [0x00FFFFD8] or after_delete[16 + changed[0]] != 0:
        raise RuntimeError("guest Image1 deletion changed unexpected Archive bytes")
    second = collect(output, "second", cli, bundle, flash, program_hash,
                     expected_live_apps_resets=args.expected_live_apps_resets)
    (output / "second-compacted.flash").write_bytes(flash.read_bytes())
    before_remove = flash.read_bytes()
    carrier_header = records(before_remove)["COLTOG"]["header"]
    run(output / "remove-program.txt", str(sender), str(bundle), str(flash),
        "UNUSED", "COLTOG", str(output / "program-removed.state"),
        "--delete-python")
    after_remove = flash.read_bytes()
    changed = [at for at in range(0x680000, 0x1000000)
               if before_remove[16 + at] != after_remove[16 + at]]
    if changed != [carrier_header + 4] or after_remove[16 + changed[0]] != 0:
        raise RuntimeError("guest program removal changed unexpected Archive bytes")
    fallback_home = boot(output, "fallback-home", cli, bundle, flash)
    launch(output, "fallback-color", cli, bundle, flash, fallback_home,
           "down down down down enter wait=300")
    if hashlib.sha256((output / "fallback-color.png").read_bytes()).hexdigest() != EVO_COLOR_SHA256:
        raise RuntimeError("EvoColor did not return after guest program removal")
    result = {"first_gc": first, "second_gc_after_guest_image_deletion": second,
              "transferred_program_screen_sha256": program_hash,
              "guest_program_removal_restored_evocolor": True,
              "scope": "guest GC on reconstructed physical exports in emulator; no hardware",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
