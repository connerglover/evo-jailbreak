"""Exercise the experimental EVOP runner on disposable emulator flash."""

from __future__ import annotations

import hashlib
import json
import argparse
from pathlib import Path
import shutil
import struct
import tempfile

from PIL import Image

from audit_launcher_registry import ROOT, audit
from build_evo_program import build as build_program
from probe_gc_boot_app import fixture, active_payloads
from probe_current_icon_gc import records
from probe_launcher_capacity import read_ram
from validate_archive_wrap import HOME_SHA256, run
from validate_layout_app_installer import EVO_COLOR_SHA256
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256


def boot(output: Path, label: str, cli: Path, bundle: Path, flash: Path) -> Path:
    state, screen = output / f"{label}.state", output / f"{label}.png"
    report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--max-cycles", "700000000",
                 "--save-state", str(state), "--screenshot", str(screen))
    if ("resets: 0 " not in report or
            hashlib.sha256(screen.read_bytes()).hexdigest() != HOME_SHA256):
        raise RuntimeError(f"{label}: failed to boot Home")
    return state


def launch(output: Path, label: str, cli: Path, bundle: Path,
           flash: Path, state: Path, keys: str) -> Image.Image:
    screen = output / f"{label}.png"
    report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(state),
                 "--keys", keys, "--max-cycles", "400000000",
                 "--save-state", str(output / f"{label}.state"),
                 "--screenshot", str(screen))
    if "resets: 0 " not in report:
        raise RuntimeError(f"{label}: guest reset")
    return Image.open(screen).convert("RGB")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed-flash", type=Path,
                        help="guest-installed runner flash for the same lifecycle checks")
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-runner-", dir=ROOT / ".build"))
    if args.installed_flash is None:
        flash, record = fixture(output, runner=True)
        origin = "host-prepared GCBOOT runner"
    else:
        flash = output / "working.flash"
        shutil.copyfile(args.installed_flash.resolve(), flash)
        state = records(flash.read_bytes())
        if (state["GCBOOT"]["status"] != 255 or state["GCBOOT"]["length"] != 4096 or
                any(state[name]["status"] != 0 for name in
                    ("BOOTMARK", "BOOTEVCA", "BOOTICON"))):
            raise RuntimeError("installed flash is not the retired GCBOOT runner state")
        origin = "guest-installed GCBOOT runner"
    first = boot(output, "fallback-home", cli, bundle, flash)
    ram = read_ram(cli, bundle, flash, first, {"record": (0x20140600, 20),
                                                "fallback": (0x20140650, 4)})
    launcher = struct.unpack("<5I", ram["record"])
    fallback = struct.unpack("<I", ram["fallback"])[0]
    if launcher[3] != 0x20160001 or fallback != 0x00fc15e9:
        raise RuntimeError("runner did not own slot-0 callback or preserve EvoColor")
    launch(output, "fallback-color", cli, bundle, flash, first,
           "down down down down enter wait=300")
    if hashlib.sha256((output / "fallback-color.png").read_bytes()).hexdigest() != EVO_COLOR_SHA256:
        raise RuntimeError("EvoColor fallback did not open")
    carrier = output / "COLTOG.py"
    built = build_program(ROOT / "sdk/examples/color_toggle.c",
                          output / "color_toggle.evop", carrier)
    before = flash.read_bytes()
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(carrier), "COLTOG", str(output / "sent.state"), "--archive")
    after = flash.read_bytes()
    if (after[16 + 0x380000:16 + 0x680000] != before[16 + 0x380000:16 + 0x680000] or
            "COLTOG" not in __import__("probe_current_icon_gc").records(after)):
        raise RuntimeError("EVOP carrier transfer failed or changed signed images")
    second = boot(output, "program-home", cli, bundle, flash)
    screen = launch(output, "program-open", cli, bundle, flash, second,
                    "down down down down enter wait=300")
    if (screen.getpixel((10, 10)) != (0, 0, 165) or
            screen.getpixel((150, 80)) != (0, 255, 255)):
        raise RuntimeError("transferred EVOP program did not draw its screen")
    original_program_hash = hashlib.sha256((output / "program-open.png").read_bytes()).hexdigest()
    red = launch(output, "program-up", cli, bundle, flash,
                 output / "program-open.state", "up wait=300")
    if red.getpixel((10, 10)) != (255, 0, 0) or red.getpixel((150, 80)) != (255, 255, 0):
        raise RuntimeError("EVOP key event did not reach the program")
    launch(output, "program-exit", cli, bundle, flash,
           output / "program-up.state", "yequ wait=300")
    if hashlib.sha256((output / "program-exit.png").read_bytes()).hexdigest() != HOME_SHA256:
        raise RuntimeError("EVOP program did not return to Home")

    newer = output / "NEWTEST.py"
    build_program(ROOT / "sdk/examples/green_panel.c", output / "green_panel.evop", newer)
    run(output / "send-new.txt", str(sender), str(bundle), str(flash),
        str(newer), "NEWTEST", str(output / "new-sent.state"), "--archive")
    newer_home = boot(output, "newer-home", cli, bundle, flash)
    green = launch(output, "newer-open", cli, bundle, flash, newer_home,
                   "down down down down enter wait=300")
    if green.getpixel((10, 10)) != (0, 255, 0) or green.getpixel((150, 100)) != (255, 255, 255):
        raise RuntimeError("newer independently transferred program did not run")
    before_delete = flash.read_bytes()
    run(output / "delete-new.txt", str(sender), str(bundle), str(flash),
        "UNUSED", "NEWTEST", str(output / "new-deleted.state"), "--delete-python")
    after_delete = flash.read_bytes()
    changed = [at for at in range(0x680000, 0x1000000)
               if before_delete[16 + at] != after_delete[16 + at]]
    if len(changed) != 1 or after_delete[16 + changed[0]] != 0:
        raise RuntimeError("program removal changed unexpected Archive bytes")
    older_home = boot(output, "older-home", cli, bundle, flash)
    launch(output, "older-open", cli, bundle, flash, older_home,
           "down down down down enter wait=300")
    if hashlib.sha256((output / "older-open.png").read_bytes()).hexdigest() != original_program_hash:
        raise RuntimeError("older program was not restored after removing the newer one")

    run(output / "delete-user.txt", str(sender), str(bundle), str(flash),
        "UNUSED", "USERAAAA", str(output / "user-deleted.state"), "--delete-python")
    gc_home = boot(output, "gc-home", cli, bundle, flash)
    menu = run(output / "gc-menu.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(gc_home),
               "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
               "--max-cycles", "2400000000", "--save-state", str(output / "gc-menu.state"),
               "--screenshot", str(output / "gc-menu.png"))
    if ("resets: 0 " not in menu or
            hashlib.sha256((output / "gc-menu.png").read_bytes()).hexdigest() != GC_MENU_SHA256):
        raise RuntimeError("runner fixture did not reach GC confirmation")
    before_gc = flash.read_bytes()
    done = run(output / "gc-done.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(output / "gc-menu.state"),
               "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
               "--save-state", str(output / "gc-done.state"),
               "--screenshot", str(output / "gc-done.png"))
    compacted = flash.read_bytes()
    if ("resets: 0 " not in done or
            hashlib.sha256((output / "gc-done.png").read_bytes()).hexdigest() != GC_DONE_SHA256 or
            active_payloads(compacted) != active_payloads(before_gc) or
            compacted[16 + 0x380000:16 + 0x680000] != before_gc[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("runner or user data changed during GarbageCollect")
    live_home = launch(output, "live-home", cli, bundle, flash,
                       output / "gc-done.state", "on wait=300")
    if hashlib.sha256((output / "live-home.png").read_bytes()).hexdigest() != HOME_SHA256:
        raise RuntimeError("Home did not return after GC in the same RAM session")
    launch(output, "live-program", cli, bundle, flash,
           output / "live-home.state", "down down down down enter wait=300")
    if hashlib.sha256((output / "live-program.png").read_bytes()).hexdigest() != original_program_hash:
        raise RuntimeError("program did not run immediately after GC")
    cold_after_gc = boot(output, "gc-cold-home", cli, bundle, flash)
    launch(output, "gc-cold-program", cli, bundle, flash, cold_after_gc,
           "down down down down enter wait=300")
    if hashlib.sha256((output / "gc-cold-program.png").read_bytes()).hexdigest() != original_program_hash:
        raise RuntimeError("program did not survive GC and cold boot")

    # A second deletion makes the guest compact Archive again. This catches
    # boot-hook state that survives the first move but remains tied to its
    # original flash address on the next move.
    run(output / "delete-second-user.txt", str(sender), str(bundle), str(flash),
        "UNUSED", "USERBBBB", str(output / "second-user-deleted.state"),
        "--delete-python")
    second_home = boot(output, "second-gc-home", cli, bundle, flash)
    second_menu = run(output / "second-gc-menu.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(second_home),
                      "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
                      "--max-cycles", "2400000000",
                      "--save-state", str(output / "second-gc-menu.state"),
                      "--screenshot", str(output / "second-gc-menu.png"))
    if ("resets: 0 " not in second_menu or
            hashlib.sha256((output / "second-gc-menu.png").read_bytes()).hexdigest()
            != GC_MENU_SHA256):
        raise RuntimeError("second runner GC menu did not reach confirmation")
    before_second_gc = flash.read_bytes()
    second_done = run(output / "second-gc-done.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state",
                      str(output / "second-gc-menu.state"),
                      "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
                      "--save-state", str(output / "second-gc-done.state"),
                      "--screenshot", str(output / "second-gc-done.png"))
    second_compacted = flash.read_bytes()
    (output / "second-compacted.flash").write_bytes(second_compacted)
    if ("resets: 0 " not in second_done or
            hashlib.sha256((output / "second-gc-done.png").read_bytes()).hexdigest()
            != GC_DONE_SHA256 or
            active_payloads(second_compacted) != active_payloads(before_second_gc) or
            second_compacted[16 + 0x380000:16 + 0x680000] !=
            before_second_gc[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("runner or user data changed during second GarbageCollect")
    second_live_home = launch(output, "second-live-home", cli, bundle, flash,
                              output / "second-gc-done.state", "on wait=300")
    if hashlib.sha256((output / "second-live-home.png").read_bytes()).hexdigest() != HOME_SHA256:
        raise RuntimeError("Home did not return after the second GC in RAM")
    launch(output, "second-live-program", cli, bundle, flash,
           output / "second-live-home.state", "down down down down enter wait=300")
    if hashlib.sha256((output / "second-live-program.png").read_bytes()).hexdigest() != original_program_hash:
        raise RuntimeError("program did not run immediately after the second GC")
    second_cold_home = boot(output, "second-gc-cold-home", cli, bundle, flash)
    launch(output, "second-gc-cold-program", cli, bundle, flash, second_cold_home,
           "down down down down enter wait=300")
    if hashlib.sha256((output / "second-gc-cold-program.png").read_bytes()).hexdigest() != original_program_hash:
        raise RuntimeError("program did not survive a second GC and cold boot")

    run(output / "delete-last.txt", str(sender), str(bundle), str(flash),
        "UNUSED", "COLTOG", str(output / "last-deleted.state"), "--delete-python")
    final_home = boot(output, "final-home", cli, bundle, flash)
    launch(output, "final-fallback", cli, bundle, flash, final_home,
           "down down down down enter wait=300")
    if hashlib.sha256((output / "final-fallback.png").read_bytes()).hexdigest() != EVO_COLOR_SHA256:
        raise RuntimeError("EvoColor fallback did not recover after program removal")
    result = {"runner_callback": f"0x{launcher[3]:08x}",
              "fallback_callback": f"0x{fallback:08x}",
              "carrier": built, "program_screen_sha256": original_program_hash,
              "active_payloads_before_gc": sum(active_payloads(before_gc).values()),
              "active_payloads_after_gc": sum(active_payloads(compacted).values()),
              "program_launch_after_gc_in_same_session": True,
              "program_launch_after_gc_cold_boot": True,
              "active_payloads_after_second_gc": sum(active_payloads(second_compacted).values()),
              "program_launch_after_second_gc_in_same_session": True,
              "program_launch_after_second_gc_cold_boot": True,
              "program_update_and_remove_recovered_prior_version": True,
              "final_evocolor_fallback": True,
              "scope": origin + " and guest-transferred program in emulator",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
