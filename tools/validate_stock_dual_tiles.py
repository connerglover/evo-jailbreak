"""Validate two separate unsigned stock-App tiles after staged guest install.

Consumes a completed segmented installer trial on disposable emulator flash.
Slot 0 hosts relocated EasyData; slot 8 points to relocated SmartPad. The
signed stock images remain byte-identical, even though slot 8 is replaced in
RAM after secure boot. No physical calculator is accessed.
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
from validate_archive_wrap import HOME_SHA256, run
from validate_layout_gc_recovery import EASYDATA_MENU_SHA256
from validate_layout_app_installer import RAM_CLEARED_SHA256, screenshot_matches
from validate_multi_app_installer import screen_run
from validate_unsigned_archive_app import SMARTPAD_OPEN_SHA256


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("segmented_evidence_dir", type=Path)
    parser.add_argument("prefilled_evidence_dir", type=Path)
    parser.add_argument("--bundle", type=Path, default=ROOT /
                        "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path, default=ROOT.parent /
                        "ti84evo-emu/target/release")
    args = parser.parse_args()
    bundle, target = args.bundle.resolve(), args.target.resolve()
    firmware = audit(bundle)
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    if (manifest["app_source"] != "relocated_stock_smartpad_easydata_tiles" or
            manifest["image"]["source_stock_app"] != "SmartPad" or
            manifest["image"]["app_id"] != "0xb8" or
            len(manifest["child_images"]) != 1 or
            manifest["child_images"][0]["source_stock_app"] != "EasyData" or
            manifest["child_images"][0]["app_id"] != "0xb9"):
        parser.error("expected the two-tile SmartPad/EasyData manifest")
    stage_dir = args.segmented_evidence_dir.resolve()
    stage_result = json.loads((stage_dir / "summary.json").read_text(encoding="utf-8"))
    if (stage_result["app_source"] != manifest["app_source"] or
            stage_result["image_sha256"] != manifest["image_sha256"] or
            not stage_result["cold_boot_and_reset_ram_opened_app"] or
            not stage_result["menu_matches_expected_before_and_after_reset"] or
            not stage_result["signed_images_preserved"] or
            not stage_result["preexisting_programs_preserved"]):
        parser.error("segmented validation does not match the two-tile build")
    fixture = args.prefilled_evidence_dir.resolve()
    prior = json.loads((fixture / "summary.json").read_text(encoding="utf-8"))
    if prior["preexisting_archive_programs"] != ["USERKEEP", "USERNEXT", "USERTHRD"]:
        parser.error("expected the three-program Archive control")
    cli = target / "evo-cli.exe"
    if not cli.is_file():
        parser.error("emulator CLI is missing")
    flash = stage_dir / "working.flash"
    home_state = stage_dir / "reset-home.state"
    installed = flash.read_bytes()
    original = (fixture / "user-programs.flash").read_bytes()
    if (installed[16 + 0x380000:16 + 0x680000] !=
            original[16 + 0x380000:16 + 0x680000] or
            installed[16 + int(prior["shifted_holder_header_vma"], 16) + 44:
                      16 + 0x1000000] !=
            original[16 + int(prior["shifted_holder_header_vma"], 16) + 44:
                     16 + 0x1000000]):
        raise RuntimeError("signed images or older Archive programs changed")
    images = [manifest["image"], manifest["child_images"][0]]
    for image in images:
        if image["signature_tlv_present"]:
            raise RuntimeError("an image has a signature TLV")
        image_vma = int(image["image_vma"], 16)
        expected = image.get("image_sha256", manifest["image_sha256"])
        current = installed[16 + image_vma:16 + image_vma + image["image_bytes"]]
        if hashlib.sha256(current).hexdigest() != expected:
            raise RuntimeError("unsigned image changed after guest Reset RAM")
    slots = struct.unpack("<9I", read_ram(cli, bundle, flash, home_state)["launchers"])
    smartpad = int(manifest["replaced_smartpad_record_vma"], 16)
    easydata = int(manifest["app_record_vma"], 16)
    if (slots[0] != easydata or slots[8] != smartpad or
            any(slots[item["index"]] != int(item["record"], 16)
                for item in firmware["records"] if item["index"] != 8)):
        raise RuntimeError("two unsigned launcher entries were not registered")
    output = Path(tempfile.mkdtemp(prefix="stock-dual-tiles-", dir=ROOT / ".build"))
    smart_keys = "down down down right right enter wait=500"
    easy_keys = "down down down down enter wait=500"
    screen_run(output, "smartpad", cli, bundle, flash, home_state, smart_keys,
               SMARTPAD_OPEN_SHA256, max_cycles=500000000, expected_resets=1)
    screen_run(output, "easydata", cli, bundle, flash, home_state,
               easy_keys + " enter wait=500", EASYDATA_MENU_SHA256,
               max_cycles=500000000, expected_resets=1)
    screen_run(output, "stock-easydata", cli, bundle, flash, home_state,
               "down down down right enter wait=500 enter wait=500",
               EASYDATA_MENU_SHA256, max_cycles=500000000, expected_resets=1)
    for name, keys, callback in (("smartpad", smart_keys,
                                  int(images[0]["callback_vma"], 16)),
                                 ("easydata", easy_keys,
                                  int(images[1]["callback_vma"], 16))):
        breakpoint_flash = output / f"break-{name}.flash"
        shutil.copyfile(flash, breakpoint_flash)
        report = run(output / f"break-{name}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(breakpoint_flash), "--load-state",
                     str(home_state), "--keys", keys, "--break",
                     f"{callback & ~1:08x}", "--max-cycles", "500000000")
        if f"stop: breakpoint pc=0x{callback & ~1:08x}" not in report:
            raise RuntimeError(f"{name} did not reach its relocated callback")
    quit_flash = screen_run(output, "smartpad-quit", cli, bundle, flash,
                            home_state, smart_keys + " yequ wait=500",
                            HOME_SHA256, max_cycles=650000000,
                            save_state=True, expected_resets=1)
    screen_run(output, "smartpad-reopen", cli, bundle, quit_flash,
               output / "smartpad-quit.state", smart_keys,
               SMARTPAD_OPEN_SHA256, max_cycles=500000000, expected_resets=1)
    second_flash = output / "second-reset.flash"
    shutil.copyfile(flash, second_flash)
    second_state = output / "second-reset.state"
    second_screen = output / "second-reset.png"
    second_reset = run(output / "second-reset.txt", str(cli), "run", str(bundle),
                       "--flash-file", str(second_flash), "--load-state",
                       str(home_state),
                       "--keys", "2nd toggle wait=300 7 wait=300 1 wait=300 2 wait=1000",
                       "--max-cycles", "800000000", "--save-state", str(second_state),
                       "--screenshot", str(second_screen))
    after_second = second_flash.read_bytes()
    if ("resets: 2 " not in second_reset or
            not screenshot_matches(second_screen, RAM_CLEARED_SHA256) or
            after_second[16 + 0x380000:16 + 0x1000000] !=
            installed[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("second guest Reset RAM changed signed images or Archive")
    second_home = output / "second-home.state"
    second_home_screen = output / "second-home.png"
    dismissed = run(output / "second-home.txt", str(cli), "run", str(bundle),
                    "--flash-file", str(second_flash), "--load-state",
                    str(second_state), "--keys", "enter wait=300",
                    "--max-cycles", "300000000", "--save-state", str(second_home),
                    "--screenshot", str(second_home_screen))
    second_slots = struct.unpack("<9I", read_ram(cli, bundle, second_flash,
                                                  second_home)["launchers"])
    if ("resets: 2 " not in dismissed or
            not screenshot_matches(second_home_screen, HOME_SHA256) or
            second_slots != slots):
        raise RuntimeError("dual launcher entries did not survive a second Reset RAM")
    screen_run(output, "second-smartpad", cli, bundle, second_flash,
               second_home, smart_keys, SMARTPAD_OPEN_SHA256,
               max_cycles=500000000, expected_resets=2)
    screen_run(output, "second-easydata", cli, bundle, second_flash,
               second_home, easy_keys + " enter wait=500", EASYDATA_MENU_SHA256,
               max_cycles=500000000, expected_resets=2)
    result = {"slot0_easydata_record": f"0x{easydata:08x}",
              "slot8_smartpad_record": f"0x{smartpad:08x}",
              "other_signed_launcher_slots_preserved": True,
              "signed_images_and_older_archive_programs_preserved": True,
              "both_unsigned_callbacks_and_screens_reached_after_reset_ram": True,
              "easydata_no_sensor_menu_reached": True,
              "stock_easydata_menu_preserved": True,
              "smartpad_quit_and_reopen_work": True,
              "both_unsigned_apps_opened_after_second_reset_ram": True,
              "evidence_dir": str(output),
              "scope": "disposable emulator only; OS-managed signature bypass and hardware not verified"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
