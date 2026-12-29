"""Exercise guest GarbageCollect after the physical-order GCFIXA install."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from probe_apps_menu_regression import FIXED_APPS_LIST_SHA256, KEYS as APPS_KEYS
from probe_current_icon_gc import records
from probe_gc_boot_app import active_payloads
from validate_archive_wrap import HOME_SHA256, run
from validate_layout_app_installer import EVO_COLOR_SHA256
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256
from validate_multi_app_installer import screen_run
from validate_unsigned_archive_app import SMARTPAD_OPEN_SHA256, launcher_pointer


def screenshot_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installed_flash", type=Path)
    parser.add_argument("--home-restore15", action="store_true",
                        help="validate the guest-installed GCFIXB replacement")
    args = parser.parse_args()
    active_name = "GCFIXB" if args.home_restore15 else "GCFIXA"
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="gc-fix-physical-gc-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(args.installed_flash.resolve(), flash)
    before = flash.read_bytes()
    before_records = records(before)
    if (before_records["GCBOOT"]["status"] != 0 or
            before_records[active_name]["status"] != 255 or
            (args.home_restore15 and before_records["GCFIXA"]["status"] != 0)):
        raise RuntimeError("source is not the installed physical-order replacement")

    cold = output / "cold.state"
    cold_screen = output / "cold.png"
    cold_report = run(output / "cold.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--max-cycles", "700000000",
                      "--save-state", str(cold), "--screenshot", str(cold_screen))
    if ("resets: 0 " not in cold_report or
            screenshot_hash(cold_screen) != HOME_SHA256 or
            launcher_pointer(cli, bundle, flash, cold) != 0x20140600):
        raise RuntimeError("installed replacement did not cold boot")

    menu_state = output / "gc-menu.state"
    menu_screen = output / "gc-menu.png"
    menu_report = run(output / "gc-menu.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(cold),
                      "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
                      "--max-cycles", "2400000000", "--save-state", str(menu_state),
                      "--screenshot", str(menu_screen))
    if "resets: 0 " not in menu_report or screenshot_hash(menu_screen) != GC_MENU_SHA256:
        raise RuntimeError("GarbageCollect menu did not open")

    done_state = output / "gc-done.state"
    done_screen = output / "gc-done.png"
    done_report = run(output / "gc-done.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(menu_state),
                      "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
                      "--save-state", str(done_state), "--screenshot", str(done_screen))
    compacted = flash.read_bytes()
    if ("resets: 0 " not in done_report or
            screenshot_hash(done_screen) != GC_DONE_SHA256 or
            compacted[16 + 0x380000:16 + 0x680000] !=
            before[16 + 0x380000:16 + 0x680000] or
            active_payloads(compacted) != active_payloads(before)):
        raise RuntimeError("GC reset or changed signed images / active Archive payloads")

    post = records(compacted)
    if (post[active_name]["status"] != 255 or
            post["E?D?S"]["length"] != 500 or
            post["E?D?S"]["status"] != 255):
        raise RuntimeError("GC lost GCFIXA or the lower AppVar")
    live_home = output / "post-gc-live-home.state"
    live_home_screen = output / "post-gc-live-home.png"
    live_home_report = run(output / "post-gc-live-home.txt", str(cli), "run",
                           str(bundle), "--flash-file", str(flash),
                           "--load-state", str(done_state),
                           "--keys", "on wait=300", "--max-cycles", "300000000",
                           "--save-state", str(live_home),
                           "--screenshot", str(live_home_screen))
    if ("resets: 0 " not in live_home_report or
            screenshot_hash(live_home_screen) != HOME_SHA256 or
            launcher_pointer(cli, bundle, flash, live_home) != 0x20140600):
        raise RuntimeError("Home or launcher did not survive GC in the live session")
    # Save the exact flash paired with this RAM state for focus/redraw tests.
    live_home_flash = output / "post-gc-live-home.flash"
    shutil.copyfile(flash, live_home_flash)
    live_apps_flash = output / "post-gc-live-apps.flash"
    shutil.copyfile(live_home_flash, live_apps_flash)
    live_apps_screen = output / "post-gc-live-apps.png"
    live_apps_report = run(output / "post-gc-live-apps.txt", str(cli), "run",
                           str(bundle), "--flash-file", str(live_apps_flash),
                           "--load-state", str(live_home),
                           "--keys", APPS_KEYS, "--max-cycles", "2200000000",
                           "--screenshot", str(live_apps_screen))
    if ("resets: 0 " not in live_apps_report or
            screenshot_hash(live_apps_screen) != FIXED_APPS_LIST_SHA256 or
            live_apps_flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
            live_home_flash.read_bytes()[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("Apps list reset or changed flash in the live post-GC session")
    post_cold = output / "post-gc-cold.state"
    post_screen = output / "post-gc-cold.png"
    post_report = run(output / "post-gc-cold.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--max-cycles", "700000000",
                      "--save-state", str(post_cold), "--screenshot", str(post_screen))
    if ("resets: 0 " not in post_report or
            screenshot_hash(post_screen) != HOME_SHA256 or
            launcher_pointer(cli, bundle, flash, post_cold) != 0x20140600):
        raise RuntimeError("replacement did not cold boot after GC")

    screen_run(output, "post-gc-evocolor", cli, bundle, flash, post_cold,
               "down down down down enter wait=300", EVO_COLOR_SHA256,
               max_cycles=300000000)
    screen_run(output, "post-gc-smartpad", cli, bundle, flash, post_cold,
               "down down down right right enter wait=300", SMARTPAD_OPEN_SHA256,
               max_cycles=300000000)
    apps_screen = output / "post-gc-apps.png"
    apps_report = run(output / "post-gc-apps.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(post_cold),
                      "--keys", APPS_KEYS, "--max-cycles", "2200000000",
                      "--screenshot", str(apps_screen))
    if ("resets: 0 " not in apps_report or
            screenshot_hash(apps_screen) != FIXED_APPS_LIST_SHA256):
        raise RuntimeError("post-GC Apps list did not open")

    result = {"gc_completed_without_reset": True,
              "active_records_preserved": sum(active_payloads(before).values()),
              "lower_appvar_preserved": True,
              "signed_images_preserved": True,
              "post_gc_live_home_and_apps_list_without_reset": True,
              "post_gc_cold_boot_and_both_apps_open": True,
              "post_gc_apps_list_without_reset": True,
              "scope": ("guest emulator GC on guest-installed GCFIXB physical-order fixture"
                        if args.home_restore15 else
                        "guest emulator GC on physical-order fixture with altered lower AppVar data"),
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
