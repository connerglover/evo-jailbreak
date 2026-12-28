"""Guest-install an original unsigned App below the corrected SmartPad hook.

Uses the synthetic twelve-record SmartPad emulator fixture. All writes target
disposable emulator flash; this program does not access physical hardware.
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
from home_icon import decode as decode_home_icon
from probe_launcher_capacity import read_ram
from validate_archive_wrap import HOME_SHA256, KEYS, run
from validate_hardware_layout_candidate import (EVO_COLOR_UP_SHA256,
                                                 HARDWARE_LINE)
from validate_layout_app_installer import (EVO_COLOR_SHA256, INSTALL_SHA256,
                                           RAM_CLEARED_SHA256, screenshot_matches)
from validate_multi_app_installer import screen_run
from validate_unsigned_archive_app import SMARTPAD_OPEN_SHA256, launcher_pointer


POST_SMARTPAD_LINE = "ARCHIVE 42 0 12 16529216"
FIXED_INSTALLER_SHA256 = "9149c17eebab3f8ddcc26e04562caa22e26e01cf8245436113af45ab562199f1"
OLD_SMARTPAD_RECORD = 0x00FC3A58


def check_custom_icon(output: Path, label: str, cli: Path, bundle: Path,
                      flash: Path, state: Path, icon: dict,
                      expected_resets: int) -> str:
    """Compare every displayed fifth-row pixel with the Archive icon asset."""
    from PIL import Image

    trial_flash = output / f"{label}.flash"
    shutil.copyfile(flash, trial_flash)
    screenshot = output / f"{label}.png"
    report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(trial_flash), "--load-state", str(state),
                 "--keys", "down down down down wait=300",
                 "--max-cycles", "300000000", "--screenshot", str(screenshot))
    if ("stop: cycle-limit" not in report or
            f"resets: {expected_resets} " not in report):
        raise RuntimeError("custom Home icon trial did not reach fifth row")
    address = int(icon["asset_vma"], 16)
    asset = trial_flash.read_bytes()[16 + address:16 + address + icon["asset_bytes"]]
    if hashlib.sha256(asset).hexdigest() != icon["asset_sha256"]:
        raise RuntimeError("custom Home icon asset changed")
    palette, pixels = decode_home_icon(asset)
    display = Image.open(screenshot).convert("RGB")
    for y in range(64):
        for x in range(64):
            value = palette[pixels[y * 64 + x]]
            r, g, b = (value >> 11) & 31, (value >> 5) & 63, value & 31
            expected = ((r << 3) | (r >> 2), (g << 2) | (g >> 4),
                        (b << 3) | (b >> 2))
            if display.getpixel((23 + x, 167 + y)) != expected:
                raise RuntimeError(f"Home icon pixel mismatch at {x},{y}")
    return hashlib.sha256(screenshot.read_bytes()).hexdigest()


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
    icon_upgrade = manifest.get("stacked_icon_upgrade", False)
    prior_ok = ((prior.get("original_unsigned_app_record") == "0x00fc2800" and
                 prior.get("prior_unsigned_smartpad_record") == "0x00fc3a58")
                if icon_upgrade else
                (prior.get("restored_layout") == HARDWARE_LINE and
                 prior.get("fixed_installer_sha256") == FIXED_INSTALLER_SHA256))
    layout_ok = ((manifest["diagnostic_line"] == "ARCHIVE 42 0 14 16524520" and
                  manifest.get("custom_icon") is not None)
                 if icon_upgrade else
                 (manifest["diagnostic_line"] == POST_SMARTPAD_LINE and
                  manifest["stacked_original_with_smartpad"]))
    if (not prior_ok or not layout_ok or
            manifest["replaced_smartpad_record_vma"] != "0x00fc3a58" or
            manifest["image"]["name"] != "EvoColor" or
            manifest["image"]["signature_tlv_present"] or
            manifest["chunk_size"] not in (1024, 4096) or
            len(manifest["stages"]) not in (3, 4, 5, 6)):
        parser.error("expected the original App stages and corrected SmartPad fixture")
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    if not cli.is_file() or not sender.is_file():
        parser.error("emulator CLI or sender is missing")
    output = Path(tempfile.mkdtemp(prefix="stacked-original-app-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(source / "working.flash", flash)
    original = flash.read_bytes()
    source_record = 0x00FC2800 if icon_upgrade else OLD_SMARTPAD_RECORD
    if launcher_pointer(cli, bundle, flash, source / "reset-home.state") != source_record:
        raise RuntimeError("source fixture does not launch the expected unsigned App")
    start = int(manifest["boot_start_vma"], 16)
    older_end = (16524520 if icon_upgrade else 16529216) + 44
    if original[16 + start:16 + older_end] != b"\xff" * (older_end - start):
        raise RuntimeError("new App target is not erased")
    for stage in manifest["stages"]:
        index = stage["index"]
        address = int(stage["target_vma"], 16)
        size = stage["bytes"]
        program = ROOT / stage["program"]
        if hashlib.sha256(program.read_bytes()).hexdigest() != stage["program_sha256"]:
            raise RuntimeError(f"stage {index} program changed")
        before = flash.read_bytes()
        if before[16 + address:16 + address + size] != b"\xff" * size:
            raise RuntimeError(f"stage {index} target is occupied")
        sent = output / f"stage-{index}-sent.state"
        run(output / f"stage-{index}-send.txt", str(sender), str(bundle),
            str(flash), str(program), "INSTALL", str(sent))
        if flash.read_bytes()[16 + 0x680000:16 + 0x1000000] != \
                before[16 + 0x680000:16 + 0x1000000]:
            raise RuntimeError(f"sending stage {index} changed Archive")
        screen = output / f"stage-{index}.png"
        report = run(output / f"stage-{index}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(sent),
                     "--keys", KEYS, "--max-cycles", "650000000",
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
        if stage is manifest["stages"][-2]:
            intermediate = output / "intermediate.flash"
            state = output / "intermediate.state"
            screen = output / "intermediate.png"
            shutil.copyfile(flash, intermediate)
            cold = run(output / "intermediate.txt", str(cli), "run", str(bundle),
                       "--flash-file", str(intermediate), "--max-cycles", "700000000",
                       "--save-state", str(state), "--screenshot", str(screen))
            if ("resets: 0 " not in cold or
                    not screenshot_matches(screen, HOME_SHA256) or
                    launcher_pointer(cli, bundle, intermediate, state) != source_record):
                raise RuntimeError("previous unsigned App failed before final boot stage")
            screen_run(output, "intermediate-smartpad", cli, bundle,
                       intermediate, state,
                       ("down down down right right enter wait=300" if icon_upgrade
                        else "down down down down enter wait=300"),
                       SMARTPAD_OPEN_SHA256, max_cycles=300000000)
    installed = flash.read_bytes()
    image = manifest["image"]
    image_vma = int(image["image_vma"], 16)
    image_bytes = installed[16 + image_vma:16 + image_vma + image["image_bytes"]]
    if hashlib.sha256(image_bytes).hexdigest() != manifest["image_sha256"]:
        raise RuntimeError("original unsigned image changed")
    cold_state = output / "cold.state"
    cold_screen = output / "cold.png"
    cold = run(output / "cold.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--max-cycles", "700000000",
               "--save-state", str(cold_state), "--screenshot", str(cold_screen))
    if "resets: 0 " not in cold or not screenshot_matches(cold_screen, HOME_SHA256):
        raise RuntimeError("new App did not cold boot")
    slots = struct.unpack("<9I", read_ram(cli, bundle, flash, cold_state)["launchers"])
    app_record = int(manifest["app_record_vma"], 16)
    if (slots[0] != app_record or slots[8] != OLD_SMARTPAD_RECORD or
            any(slots[item["index"]] != int(item["record"], 16)
                for item in firmware["records"] if item["index"] != 8)):
        raise RuntimeError("original App and prior SmartPad launchers were not registered")
    icon_hashes = []
    if manifest.get("custom_icon"):
        icon_hashes.append(check_custom_icon(output, "custom-icon-cold", cli,
                                             bundle, flash, cold_state,
                                             manifest["custom_icon"], 0))
    color_keys = "down down down down enter wait=500"
    smart_keys = "down down down right right enter wait=500"
    screen_run(output, "color", cli, bundle, flash, cold_state,
               color_keys, EVO_COLOR_SHA256, max_cycles=500000000)
    screen_run(output, "smartpad", cli, bundle, flash, cold_state,
               smart_keys, SMARTPAD_OPEN_SHA256, max_cycles=500000000)
    screen_run(output, "color-up", cli, bundle, flash, cold_state,
               "down down down down enter wait=300 up wait=300",
               EVO_COLOR_UP_SHA256, max_cycles=420000000)
    quit_flash = screen_run(output, "color-quit", cli, bundle, flash,
                            cold_state, "down down down down enter wait=300 yequ wait=500",
                            HOME_SHA256, max_cycles=420000000, save_state=True)
    screen_run(output, "color-reopen", cli, bundle, quit_flash,
               output / "color-quit.state", color_keys,
               EVO_COLOR_SHA256, max_cycles=500000000)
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
        raise RuntimeError("new App failed guest Reset RAM")
    home_state = output / "reset-home.state"
    home_screen = output / "reset-home.png"
    run(output / "reset-home.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(reset_state),
        "--keys", "enter wait=300", "--max-cycles", "300000000",
        "--save-state", str(home_state), "--screenshot", str(home_screen))
    if (not screenshot_matches(home_screen, HOME_SHA256) or
            struct.unpack("<9I", read_ram(cli, bundle, flash,
                                          home_state)["launchers"]) != slots):
        raise RuntimeError("launchers changed after guest Reset RAM")
    if manifest.get("custom_icon"):
        icon_hashes.append(check_custom_icon(output, "custom-icon-reset", cli,
                                             bundle, flash, home_state,
                                             manifest["custom_icon"], 1))
    screen_run(output, "reset-color", cli, bundle, flash, home_state,
               color_keys, EVO_COLOR_SHA256, max_cycles=500000000,
               expected_resets=1)
    screen_run(output, "reset-smartpad", cli, bundle, flash, home_state,
               smart_keys, SMARTPAD_OPEN_SHA256, max_cycles=500000000,
               expected_resets=1)
    second_flash = output / "second-reset.flash"
    shutil.copyfile(flash, second_flash)
    second_state = output / "second-reset.state"
    second_screen = output / "second-reset.png"
    second = run(output / "second-reset.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(second_flash), "--load-state", str(home_state),
                 "--keys", "2nd toggle wait=300 7 wait=300 1 wait=300 2 wait=1000",
                 "--max-cycles", "800000000", "--save-state", str(second_state),
                 "--screenshot", str(second_screen))
    if ("resets: 2 " not in second or
            not screenshot_matches(second_screen, RAM_CLEARED_SHA256) or
            second_flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
            installed[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("second guest Reset RAM changed Archive or signed images")
    second_home = output / "second-home.state"
    second_home_screen = output / "second-home.png"
    run(output / "second-home.txt", str(cli), "run", str(bundle),
        "--flash-file", str(second_flash), "--load-state", str(second_state),
        "--keys", "enter wait=300", "--max-cycles", "300000000",
        "--save-state", str(second_home), "--screenshot", str(second_home_screen))
    if (not screenshot_matches(second_home_screen, HOME_SHA256) or
            struct.unpack("<9I", read_ram(cli, bundle, second_flash,
                                          second_home)["launchers"]) != slots):
        raise RuntimeError("launchers changed after second guest Reset RAM")
    if manifest.get("custom_icon"):
        icon_hashes.append(check_custom_icon(output, "custom-icon-second-reset",
                                             cli, bundle, second_flash, second_home,
                                             manifest["custom_icon"], 2))
    if icon_hashes and (len(icon_hashes) != 3 or len(set(icon_hashes)) != 1):
        raise RuntimeError("custom icon display changed across RAM resets")
    screen_run(output, "second-color", cli, bundle, second_flash, second_home,
               color_keys, EVO_COLOR_SHA256, max_cycles=500000000,
               expected_resets=2)
    screen_run(output, "second-smartpad", cli, bundle, second_flash, second_home,
               smart_keys, SMARTPAD_OPEN_SHA256, max_cycles=500000000,
               expected_resets=2)
    result = {"original_app_source": manifest["app_source"],
              "original_unsigned_app_record": f"0x{app_record:08x}",
              "prior_unsigned_smartpad_record": f"0x{OLD_SMARTPAD_RECORD:08x}",
              "both_apps_opened_before_and_after_two_reset_ram_cycles": True,
              "original_app_up_and_yequ_work": True,
              "older_archive_and_signed_images_preserved": True,
              "intermediate_smartpad_opened": True,
              "custom_icon_pixel_exact_across_boot_and_two_resets":
              bool(icon_hashes) and len(set(icon_hashes)) == 1,
              "custom_icon_screenshot_sha256": icon_hashes[0] if icon_hashes else None,
              "scope": ("synthetic fourteen-record emulator layout; no physical write or full backup"
                        if icon_upgrade else
                        "synthetic twelve-record emulator layout; no physical write or full backup"),
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
