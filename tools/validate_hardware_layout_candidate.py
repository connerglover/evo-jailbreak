"""Recreate the reported 10-record hardware Archive shape in the emulator.

All writes are to disposable emulator flash. This tests a layout-specific
unsigned App candidate, not the physical calculator's record contents.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import tempfile

from audit_launcher_registry import ROOT, audit
from build_layout_app_installer import build_installer
from validate_archive_wrap import HOME_SHA256, KEYS, run
from validate_layout_app_installer import (EVO_COLOR_SHA256, INSTALL_SHA256, RAM_CLEARED_SHA256,
                                           STALE_SHA256,
                                           screenshot_matches)
from validate_unsigned_archive_app import SMARTPAD_OPEN_SHA256, launcher_pointer


HARDWARE_LINE = "ARCHIVE 42 0 10 16531352"
HARDWARE_HEADER = 16531352
FIRST_HEADER = 0x00FFFFD4
EVO_COLOR_SELECTED_SHA256 = "9b6786d24942a09650b73fb49e799334a28d53143edefbc7987ed228e5c22abc"
EVO_COLOR_UP_SHA256 = "9c22aaa80e5d1c83f690578aa9fd238feb17939bb547206f55f5cee98504eca8"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path,
                        default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path,
                        default=ROOT.parent / "ti84evo-emu/target/release")
    parser.add_argument("--original-evocolor", action="store_true",
                        help="test original unsigned EvoColor instead of relocated SmartPad")
    parser.add_argument("--dynamic-archive-count", action="store_true",
                        help="test active-header counting after older Archive deletion")
    args = parser.parse_args()
    bundle, target = args.bundle.resolve(), args.target.resolve()
    audit(bundle)
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    output = Path(tempfile.mkdtemp(prefix="hardware-layout-candidate-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    run(output / "provision.txt", str(cli), "provision", str(bundle),
        "--flash-file", str(flash))
    pristine = flash.read_bytes()
    cursor = FIRST_HEADER
    programs = []
    for index, length in enumerate([24502] * 5 + [24506] * 5):
        name = f"USER{index:04d}"
        data = (f"# {name}\n".encode("ascii") + b"X" * length)[:length]
        source = output / f"{name}.py"
        source.write_bytes(data)
        before = flash.read_bytes()
        run(output / f"{name}-send.txt", str(sender), str(bundle), str(flash),
            str(source), name, str(output / f"{name}.state"), "--archive")
        after = flash.read_bytes()
        actual_length = struct.unpack_from("<I", after, 16 + cursor + 16)[0]
        if (after[16 + cursor:16 + cursor + 4] != b"2TE#" or
                actual_length != length + 34 or
                after[16 + cursor + 44:16 + 0x1000000] !=
                before[16 + cursor + 44:16 + 0x1000000] or
                after[16 + 0x380000:16 + 0x680000] !=
                pristine[16 + 0x380000:16 + 0x680000]):
            raise RuntimeError(f"guest did not archive {name} at expected header")
        programs.append({"name": name, "bytes": length,
                         "header_vma": f"0x{cursor:08x}"})
        cursor -= ((actual_length + 3) & ~3) + 44
    if cursor != HARDWARE_HEADER or flash.read_bytes()[16 + cursor:16 + cursor + 4] != b"\xff" * 4:
        raise RuntimeError(f"ten guest records did not reproduce hardware address: {cursor:#x}")
    preinstall = flash.read_bytes()
    program = output / "INSTALL.py"
    manifest = build_installer(
        HARDWARE_LINE, bundle, program,
        source=ROOT / "payload/evo_color_app.c" if args.original_evocolor else None,
        name="EvoColor", stock_smartpad=not args.original_evocolor,
        dynamic_archive_count=args.dynamic_archive_count)
    record = int(manifest["app_record_vma"], 16)
    expected_open = EVO_COLOR_SHA256 if args.original_evocolor else SMARTPAD_OPEN_SHA256
    run(output / "install-send.txt", str(sender), str(bundle), str(flash),
        str(program), "INSTALL", str(output / "install-sent.state"))
    install = run(output / "install.txt", str(cli), "run", str(bundle),
                  "--flash-file", str(flash), "--load-state",
                  str(output / "install-sent.state"), "--keys", KEYS,
                  "--max-cycles", "650000000",
                  "--screenshot", str(output / "install.png"))
    installed = flash.read_bytes()
    if ("resets: 0" not in install or
            not screenshot_matches(output / "install.png", INSTALL_SHA256) or
            installed[16 + HARDWARE_HEADER + 44:16 + 0x1000000] !=
            preinstall[16 + HARDWARE_HEADER + 44:16 + 0x1000000] or
            installed[16 + 0x380000:16 + 0x680000] !=
            pristine[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("ten-record SmartPad installation changed protected bytes")
    # The first install adds two headers, so the original layout-specific
    # program must reject a second run before touching flash.
    second_state = output / "second-sent.state"
    run(output / "second-send.txt", str(sender), str(bundle), str(flash),
        str(program), "INSTALL", str(second_state))
    second_before = flash.read_bytes()
    second = run(output / "second.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(second_state),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--screenshot", str(output / "second.png"))
    if ("resets: 0" not in second or
            not screenshot_matches(output / "second.png", STALE_SHA256) or
            flash.read_bytes()[16 + 0x680000:16 + 0x1000000] !=
            second_before[16 + 0x680000:16 + 0x1000000]):
        raise RuntimeError("second App attempt did not refuse without Archive changes")
    cold_state = output / "cold.state"
    cold = run(output / "cold.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--max-cycles", "700000000",
               "--save-state", str(cold_state), "--screenshot", str(output / "cold.png"))
    if ("resets: 0" not in cold or
            not screenshot_matches(output / "cold.png", HOME_SHA256) or
            launcher_pointer(cli, bundle, flash, cold_state) != record):
        raise RuntimeError("ten-record SmartPad did not register after cold boot")
    opened = run(output / "open.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(cold_state),
                 "--keys", "down down down down enter wait=300",
                 "--max-cycles", "300000000", "--screenshot", str(output / "open.png"))
    if ("resets: 0" not in opened or
            not screenshot_matches(output / "open.png", expected_open)):
        raise RuntimeError("ten-record unsigned App did not open")
    up_screen_sha256 = None
    if args.original_evocolor:
        selected_report = run(output / "selected.txt", str(cli), "run", str(bundle),
                              "--flash-file", str(flash), "--load-state", str(cold_state),
                              "--keys", "down down down down wait=300",
                              "--max-cycles", "300000000",
                              "--screenshot", str(output / "selected.png"))
        if ("resets: 0" not in selected_report or
                not screenshot_matches(output / "selected.png", EVO_COLOR_SELECTED_SHA256)):
            raise RuntimeError("ten-record original App tile did not show EvoColor")
        up_report = run(output / "up.txt", str(cli), "run", str(bundle),
                        "--flash-file", str(flash), "--load-state", str(cold_state),
                        "--keys", "down down down down enter wait=300 up wait=300",
                        "--max-cycles", "420000000",
                        "--screenshot", str(output / "up.png"))
        up_screen_sha256 = hashlib.sha256((output / "up.png").read_bytes()).hexdigest()
        if ("resets: 0" not in up_report or
                up_screen_sha256 != EVO_COLOR_UP_SHA256):
            raise RuntimeError("ten-record original App did not react to Up")
    quit_state = output / "quit.state"
    quit_report = run(output / "quit.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(cold_state),
                      "--keys", "down down down down enter wait=300 yequ wait=500",
                      "--max-cycles", "420000000", "--save-state", str(quit_state),
                      "--screenshot", str(output / "quit.png"))
    if ("resets: 0" not in quit_report or
            not screenshot_matches(output / "quit.png", HOME_SHA256)):
        raise RuntimeError("ten-record relocated SmartPad did not return Home")
    reopened_after_quit = run(output / "reopen-after-quit.txt", str(cli), "run",
                              str(bundle), "--flash-file", str(flash),
                              "--load-state", str(quit_state),
                              "--keys", "down down down down enter wait=300",
                              "--max-cycles", "300000000",
                              "--screenshot", str(output / "reopen-after-quit.png"))
    if ("resets: 0" not in reopened_after_quit or
            not screenshot_matches(output / "reopen-after-quit.png", expected_open)):
        raise RuntimeError("ten-record unsigned App vanished after exit")
    reset_state = output / "reset.state"
    reset = run(output / "reset.txt", str(cli), "run", str(bundle),
                "--flash-file", str(flash), "--load-state", str(cold_state),
                "--keys", "2nd toggle wait=300 7 wait=300 1 wait=300 2 wait=1000",
                "--max-cycles", "800000000", "--save-state", str(reset_state),
                "--screenshot", str(output / "reset.png"))
    if ("resets: 1 " not in reset or
            not screenshot_matches(output / "reset.png", RAM_CLEARED_SHA256) or
            flash.read_bytes()[16 + 0x680000:16 + 0x1000000] !=
            installed[16 + 0x680000:16 + 0x1000000]):
        raise RuntimeError("ten-record SmartPad did not survive guest Reset RAM")
    reset_home = output / "reset-home.state"
    run(output / "reset-home.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(reset_state),
        "--keys", "enter wait=300", "--max-cycles", "300000000",
        "--save-state", str(reset_home), "--screenshot", str(output / "reset-home.png"))
    reopened = run(output / "reset-open.txt", str(cli), "run", str(bundle),
                   "--flash-file", str(flash), "--load-state", str(reset_home),
                   "--keys", "down down down down enter wait=300",
                   "--max-cycles", "300000000", "--screenshot", str(output / "reset-open.png"))
    if (launcher_pointer(cli, bundle, flash, reset_home) != record or
            "resets: 1 " not in reopened or
            not screenshot_matches(output / "reset-open.png", expected_open)):
        raise RuntimeError("ten-record unsigned App did not reopen after guest Reset RAM")
    deleted_older_program_survived = None
    if args.dynamic_archive_count:
        deleted_flash = output / "deleted-older.flash"
        deleted = bytearray(flash.read_bytes())
        status = 16 + int(programs[1]["header_vma"], 16) + 4
        if deleted[status] != 0xff:
            raise RuntimeError("older program is not active before deletion probe")
        deleted[status] = 0
        deleted_flash.write_bytes(deleted)
        deleted_state = output / "deleted-older-home.state"
        deleted_boot = run(output / "deleted-older-home.txt", str(cli),
                           "run", str(bundle), "--flash-file", str(deleted_flash),
                           "--max-cycles", "700000000", "--save-state",
                           str(deleted_state), "--screenshot",
                           str(output / "deleted-older-home.png"))
        if ("resets: 0 " not in deleted_boot or
                not screenshot_matches(output / "deleted-older-home.png", HOME_SHA256) or
                launcher_pointer(cli, bundle, deleted_flash, deleted_state) != record):
            raise RuntimeError("dynamic single-App hook failed after older record deletion")
        deleted_open = run(output / "deleted-older-open.txt", str(cli),
                           "run", str(bundle), "--flash-file", str(deleted_flash),
                           "--load-state", str(deleted_state),
                           "--keys", "down down down down enter wait=300",
                           "--max-cycles", "300000000", "--screenshot",
                           str(output / "deleted-older-open.png"))
        if ("resets: 0 " not in deleted_open or
                not screenshot_matches(output / "deleted-older-open.png", expected_open)):
            raise RuntimeError("unsigned App did not open after older record deletion")
        deleted_reset_state = output / "deleted-older-reset.state"
        deleted_reset = run(output / "deleted-older-reset.txt", str(cli),
                            "run", str(bundle), "--flash-file", str(deleted_flash),
                            "--load-state", str(deleted_state),
                            "--keys", "2nd toggle wait=300 7 wait=300 1 wait=300 2 wait=1000",
                            "--max-cycles", "800000000", "--save-state",
                            str(deleted_reset_state), "--screenshot",
                            str(output / "deleted-older-reset.png"))
        if ("resets: 1 " not in deleted_reset or
                not screenshot_matches(output / "deleted-older-reset.png",
                                       RAM_CLEARED_SHA256) or
                deleted_flash.read_bytes()[16 + 0x680000:16 + 0x1000000] !=
                bytes(deleted)[16 + 0x680000:16 + 0x1000000]):
            raise RuntimeError("Reset RAM changed Archive after older record deletion")
        deleted_reset_home = output / "deleted-older-reset-home.state"
        run(output / "deleted-older-reset-home.txt", str(cli), "run",
            str(bundle), "--flash-file", str(deleted_flash), "--load-state",
            str(deleted_reset_state), "--keys", "enter wait=300",
            "--max-cycles", "300000000", "--save-state",
            str(deleted_reset_home), "--screenshot",
            str(output / "deleted-older-reset-home.png"))
        deleted_reopen = run(output / "deleted-older-reset-open.txt", str(cli),
                             "run", str(bundle), "--flash-file", str(deleted_flash),
                             "--load-state", str(deleted_reset_home),
                             "--keys", "down down down down enter wait=300",
                             "--max-cycles", "300000000", "--screenshot",
                             str(output / "deleted-older-reset-open.png"))
        if (launcher_pointer(cli, bundle, deleted_flash, deleted_reset_home) != record or
                "resets: 1 " not in deleted_reopen or
                not screenshot_matches(output / "deleted-older-reset-open.png",
                                       expected_open)):
            raise RuntimeError("unsigned App did not reopen after deletion and Reset RAM")
        deleted_older_program_survived = True
    result = {"reported_hardware_line": HARDWARE_LINE,
              "synthetic_guest_programs": programs,
              "installer_sha256": hashlib.sha256(program.read_bytes()).hexdigest(),
              "app_source": manifest["app_source"],
              "open_screen_sha256": expected_open,
              "up_screen_sha256": up_screen_sha256,
              "app_record_vma": f"0x{record:08x}",
              "cold_boot_and_reset_ram_opened_unsigned_app": True,
              "unsigned_app_reopened_after_exit_without_reset": True,
              "preexisting_programs_and_signed_images_preserved": True,
              "second_app_refused_without_flash_changes": True,
              "dynamic_archive_count": args.dynamic_archive_count,
              "deleted_older_program_survived": deleted_older_program_survived,
              "evidence_dir": str(output),
              "scope": "synthetic ten-record layout on disposable emulator flash; no physical write"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
