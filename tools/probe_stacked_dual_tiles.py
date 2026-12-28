"""Stage two unsigned App tiles below an already installed SmartPad hook.

The source is the synthetic ten-record corrected-SmartPad emulator fixture.
Guest Python performs every Archive write on disposable flash. The physical
calculator is never accessed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile

from audit_launcher_registry import ROOT, audit
from probe_launcher_capacity import read_ram
from validate_archive_wrap import HOME_SHA256, KEYS, run
from validate_hardware_layout_candidate import HARDWARE_LINE
from validate_layout_app_installer import (INSTALL_SHA256, RAM_CLEARED_SHA256,
                                           screenshot_matches)
from validate_layout_gc_recovery import EASYDATA_MENU_SHA256
from validate_multi_app_installer import screen_run
from validate_unsigned_archive_app import SMARTPAD_OPEN_SHA256, launcher_pointer


FIXED_INSTALLER_SHA256 = "9149c17eebab3f8ddcc26e04562caa22e26e01cf8245436113af45ab562199f1"
POST_SMARTPAD_LINE = "ARCHIVE 42 0 12 16529216"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("smartpad_evidence_dir", type=Path)
    parser.add_argument("--bundle", type=Path, default=ROOT /
                        "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path, default=ROOT.parent /
                        "ti84evo-emu/target/release")
    args = parser.parse_args()
    bundle, target = args.bundle.resolve(), args.target.resolve()
    firmware = audit(bundle)
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    source = args.smartpad_evidence_dir.resolve()
    prior = json.loads((source / "summary.json").read_text(encoding="utf-8"))
    if (prior["restored_layout"] != HARDWARE_LINE or
            prior["fixed_installer_sha256"] != FIXED_INSTALLER_SHA256 or
            manifest["diagnostic_line"] != POST_SMARTPAD_LINE or
            manifest["app_source"] != "relocated_stock_smartpad_easydata_tiles" or
            not manifest["stacked_existing_smartpad"] or
            manifest["chunk_size"] != 4096 or
            len(manifest["stages"]) != 27):
        parser.error("expected the corrected SmartPad and 4,096-byte stacked build")
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    if not cli.is_file() or not sender.is_file():
        parser.error("emulator CLI or sender is missing")
    output = Path(tempfile.mkdtemp(prefix="stacked-dual-tiles-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(source / "working.flash", flash)
    original = flash.read_bytes()
    old_record = launcher_pointer(cli, bundle, flash, source / "reset-home.state")
    if old_record != 16530008:
        raise RuntimeError("source fixture does not have the corrected SmartPad launcher")
    start = int(manifest["boot_start_vma"], 16)
    older_end = 16529216 + 44
    if original[16 + start:16 + older_end] != bytes([255]) * (older_end - start):
        raise RuntimeError("stacked installation target is not erased")
    intermediate_boots = {}
    for stage in manifest["stages"]:
        index = stage["index"]
        address = int(stage["target_vma"], 16)
        size = stage["bytes"]
        program = Path(stage["program"])
        if hashlib.sha256(program.read_bytes()).hexdigest() != stage["program_sha256"]:
            raise RuntimeError(f"stage {index} program changed")
        before = flash.read_bytes()
        if before[16 + address:16 + address + size] != bytes([255]) * size:
            raise RuntimeError(f"stage {index} target is occupied")
        sent_state = output / f"stage-{index:02d}-sent.state"
        run(output / f"stage-{index:02d}-send.txt", str(sender), str(bundle),
            str(flash), str(program), "INSTALL", str(sent_state))
        if (flash.read_bytes()[16 + 0x680000:16 + 0x1000000] !=
                before[16 + 0x680000:16 + 0x1000000]):
            raise RuntimeError(f"sending stage {index} changed Archive before execution")
        screen = output / f"stage-{index:02d}.png"
        report = run(output / f"stage-{index:02d}.txt", str(cli), "run",
                     str(bundle), "--flash-file", str(flash), "--load-state",
                     str(sent_state), "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screen))
        after = flash.read_bytes()
        if ("resets: 0 " not in report or
                not screenshot_matches(screen, INSTALL_SHA256) or
                hashlib.sha256(after[16 + address:16 + address + size]).hexdigest() !=
                stage["content_sha256"] or
                after[16 + start:16 + address] != before[16 + start:16 + address] or
                after[16 + address + size:16 + older_end] !=
                before[16 + address + size:16 + older_end] or
                after[16 + older_end:16 + 0x1000000] !=
                original[16 + older_end:16 + 0x1000000] or
                after[16 + 0x380000:16 + 0x680000] !=
                original[16 + 0x380000:16 + 0x680000]):
            raise RuntimeError(f"stage {index} changed unexpected flash or guest state")
        if index in (0, len(manifest["stages"]) - 2):
            intermediate_flash = output / f"intermediate-{index:02d}.flash"
            intermediate_state = output / f"intermediate-{index:02d}.state"
            intermediate_screen = output / f"intermediate-{index:02d}.png"
            shutil.copyfile(flash, intermediate_flash)
            cold = run(output / f"intermediate-{index:02d}.txt", str(cli), "run",
                       str(bundle), "--flash-file", str(intermediate_flash),
                       "--max-cycles", "700000000", "--save-state",
                       str(intermediate_state), "--screenshot", str(intermediate_screen))
            if ("resets: 0 " not in cold or
                    not screenshot_matches(intermediate_screen, HOME_SHA256) or
                    launcher_pointer(cli, bundle, intermediate_flash,
                                     intermediate_state) != old_record):
                raise RuntimeError(f"existing SmartPad failed before final stage {index}")
            screen_run(output, f"intermediate-{index:02d}-smartpad", cli,
                       bundle, intermediate_flash, intermediate_state,
                       "down down down down enter wait=300",
                       SMARTPAD_OPEN_SHA256, max_cycles=300000000)
            intermediate_boots[str(index)] = "existing SmartPad opened"
    installed = flash.read_bytes()
    cold_state = output / "cold.state"
    cold_screen = output / "cold.png"
    cold = run(output / "cold.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--max-cycles", "700000000",
               "--save-state", str(cold_state), "--screenshot", str(cold_screen))
    if "resets: 0 " not in cold or not screenshot_matches(cold_screen, HOME_SHA256):
        raise RuntimeError("stacked two-tile installation did not cold boot")
    slots = struct.unpack("<9I", read_ram(cli, bundle, flash, cold_state)["launchers"])
    easydata = int(manifest["app_record_vma"], 16)
    smartpad = int(manifest["replaced_smartpad_record_vma"], 16)
    if (slots[0] != easydata or slots[8] != smartpad or
            any(slots[item["index"]] != int(item["record"], 16)
                for item in firmware["records"] if item["index"] != 8)):
        raise RuntimeError("old and new boot hooks did not leave the expected launchers")
    screen_run(output, "easydata", cli, bundle, flash, cold_state,
               "down down down down enter wait=500 enter wait=500",
               EASYDATA_MENU_SHA256, max_cycles=500000000)
    screen_run(output, "smartpad", cli, bundle, flash, cold_state,
               "down down down right right enter wait=500",
               SMARTPAD_OPEN_SHA256, max_cycles=500000000)
    reset_state = output / "reset.state"
    reset_screen = output / "reset.png"
    reset = run(output / "reset.txt", str(cli), "run", str(bundle),
                "--flash-file", str(flash), "--load-state", str(cold_state),
                "--keys", "2nd toggle wait=300 7 wait=300 1 wait=300 2 wait=1000",
                "--max-cycles", "800000000", "--save-state", str(reset_state),
                "--screenshot", str(reset_screen))
    if ("resets: 1 " not in reset or
            not screenshot_matches(reset_screen, RAM_CLEARED_SHA256) or
            flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
            installed[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("stacked installation did not survive guest Reset RAM")
    home_state = output / "reset-home.state"
    home_screen = output / "reset-home.png"
    run(output / "reset-home.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(reset_state),
        "--keys", "enter wait=300", "--max-cycles", "300000000",
        "--save-state", str(home_state), "--screenshot", str(home_screen))
    if (not screenshot_matches(home_screen, HOME_SHA256) or
            struct.unpack("<9I", read_ram(cli, bundle, flash,
                                          home_state)["launchers"]) != slots):
        raise RuntimeError("stacked launchers changed after guest Reset RAM")
    screen_run(output, "reset-easydata", cli, bundle, flash, home_state,
               "down down down down enter wait=500 enter wait=500",
               EASYDATA_MENU_SHA256, max_cycles=500000000, expected_resets=1)
    screen_run(output, "reset-smartpad", cli, bundle, flash, home_state,
               "down down down right right enter wait=500",
               SMARTPAD_OPEN_SHA256, max_cycles=500000000, expected_resets=1)
    result = {"source_fixed_smartpad_record": f"0x{old_record:08x}",
              "old_hook_and_records_preserved": True,
              "intermediate_cold_boots": intermediate_boots,
              "new_slot0_easydata_record": f"0x{easydata:08x}",
              "new_slot8_smartpad_record": f"0x{smartpad:08x}",
              "both_tiles_opened_before_and_after_reset_ram": True,
              "signed_images_and_older_archive_preserved": True,
              "evidence_dir": str(output),
              "scope": "synthetic twelve-record emulator layout; no physical write or full device backup"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
