"""Exercise staged unsigned App writes on disposable TI-84 Evo emulator flash.

The input is a build_segmented_app_installer.py manifest plus the completed
three-program prefilled Archive fixture. No physical calculator is accessed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from validate_archive_wrap import HOME_SHA256, KEYS, run
from validate_layout_app_installer import (EVO_COLOR_SHA256, INSTALL_SHA256,
                                           RAM_CLEARED_SHA256, STALE_SHA256,
                                           screenshot_matches)
from validate_unsigned_archive_app import launcher_pointer

PARTIAL_STAGE_SHA256 = "8d2ac9cc59faf3238a792986db45e58b52396bc776a7c329011b22d825d98b8a"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("prefilled_evidence_dir", type=Path)
    parser.add_argument("--expected-open-sha256", default=EVO_COLOR_SHA256)
    parser.add_argument("--expected-menu-sha256",
                        help="check Enter from the opening screen against this menu screenshot")
    parser.add_argument("--bundle", type=Path,
                        default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path,
                        default=ROOT.parent / "ti84evo-emu/target/release")
    args = parser.parse_args()
    bundle, target = args.bundle.resolve(), args.target.resolve()
    audit(bundle)
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    prefilled = args.prefilled_evidence_dir.resolve()
    prior = json.loads((prefilled / "summary.json").read_text(encoding="utf-8"))
    if (prior["preexisting_archive_programs"] != ["USERKEEP", "USERNEXT", "USERTHRD"] or
            manifest["preexisting_headers"] != 3 or
            manifest["diagnostic_line"] !=
            f"ARCHIVE 42 0 3 {int(prior['shifted_holder_header_vma'], 16)}"):
        parser.error("manifest does not match the three-program Archive fixture")
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    for binary in (cli, sender):
        if not binary.is_file():
            parser.error(f"missing emulator tool: {binary}")
    output = Path(tempfile.mkdtemp(prefix="segmented-app-validator-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(prefilled / "user-programs.flash", flash)
    original = flash.read_bytes()
    holder_start = int(manifest["holder_start_vma"], 16)
    boot_start = int(manifest["boot_start_vma"], 16)
    header = int(prior["shifted_holder_header_vma"], 16)
    record = int(manifest["app_record_vma"], 16)
    if original[16 + boot_start:16 + header + 44] != b"\xff" * (header + 44 - boot_start):
        raise RuntimeError("segmented installation target is not entirely erased")

    completed = []
    for stage in manifest["stages"]:
        index = stage["index"]
        address = int(stage["target_vma"], 16)
        size = stage["bytes"]
        before = flash.read_bytes()
        if before[16 + address:16 + address + size] != b"\xff" * size:
            raise RuntimeError(f"stage {index} target is no longer erased")
        program = Path(stage["program"])
        if hashlib.sha256(program.read_bytes()).hexdigest() != stage["program_sha256"]:
            raise RuntimeError(f"stage {index} Python program changed")
        if stage["label"] == "boot-record":
            missing = bytearray(before)
            removed_stage = manifest["stages"][1]
            removed_at = 16 + int(removed_stage["target_vma"], 16)
            missing[removed_at:removed_at + removed_stage["bytes"]] = (
                b"\xff" * removed_stage["bytes"])
            negative_flash = output / "missing-stage.flash"
            negative_flash.write_bytes(missing)
            negative_state = output / "missing-stage-sent.state"
            run(output / "missing-stage-send.txt", str(sender), str(bundle),
                str(negative_flash), str(program), "INSTALL", str(negative_state))
            negative_screen = output / "missing-stage.png"
            negative_report = run(output / "missing-stage.txt", str(cli), "run",
                                  str(bundle), "--flash-file", str(negative_flash),
                                  "--load-state", str(negative_state), "--keys", KEYS,
                                  "--max-cycles", "650000000",
                                  "--screenshot", str(negative_screen))
            if ("resets: 0" not in negative_report or
                    not screenshot_matches(negative_screen, STALE_SHA256) or
                    negative_flash.read_bytes()[16 + boot_start:16 + header + 44] !=
                    missing[16 + boot_start:16 + header + 44]):
                raise RuntimeError("final stage did not refuse a missing data stage")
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
        region = after[16 + address:16 + address + size]
        if ("resets: 0" not in report or
                not screenshot_matches(screen, INSTALL_SHA256) or
                hashlib.sha256(region).hexdigest() != stage["content_sha256"] or
                after[16 + boot_start:16 + address] != before[16 + boot_start:16 + address] or
                after[16 + address + size:16 + header + 44] !=
                before[16 + address + size:16 + header + 44] or
                after[16 + 0x380000:16 + 0x680000] !=
                original[16 + 0x380000:16 + 0x680000]):
            raise RuntimeError(f"stage {index} did not write exactly its expected Archive range")
        completed.append({"index": index, "bytes": size, "target_vma": stage["target_vma"]})
        if index == 0:
            repeat_before = flash.read_bytes()
            repeat_state = output / "stage-00-repeat-sent.state"
            run(output / "stage-00-repeat-send.txt", str(sender), str(bundle),
                str(flash), str(program), "INSTALL", str(repeat_state))
            repeat_screen = output / "stage-00-repeat.png"
            repeat_report = run(output / "stage-00-repeat.txt", str(cli), "run",
                                str(bundle), "--flash-file", str(flash),
                                "--load-state", str(repeat_state), "--keys", KEYS,
                                "--max-cycles", "650000000",
                                "--screenshot", str(repeat_screen))
            if ("resets: 0" not in repeat_report or
                    not screenshot_matches(repeat_screen, INSTALL_SHA256) or
                    flash.read_bytes()[16 + 0x680000:16 + 0x1000000] !=
                    repeat_before[16 + 0x680000:16 + 0x1000000]):
                raise RuntimeError("completed data stage did not rerun as a flash no-op")
            first_written = next((offset for offset, byte in enumerate(region)
                                  if byte != 0xff), None)
            if first_written is None:
                raise RuntimeError("first stage has no data to test partial-write refusal")
            partial = bytearray(original)
            partial[16 + address + first_written] = region[first_written]
            partial_flash = output / "partial-stage.flash"
            partial_flash.write_bytes(partial)
            partial_state = output / "partial-stage-sent.state"
            run(output / "partial-stage-send.txt", str(sender), str(bundle),
                str(partial_flash), str(program), "INSTALL", str(partial_state))
            partial_before = partial_flash.read_bytes()
            partial_screen = output / "partial-stage.png"
            partial_report = run(output / "partial-stage.txt", str(cli), "run",
                                 str(bundle), "--flash-file", str(partial_flash),
                                 "--load-state", str(partial_state), "--keys", KEYS,
                                 "--max-cycles", "650000000",
                                 "--screenshot", str(partial_screen))
            if ("resets: 0" not in partial_report or
                    not screenshot_matches(partial_screen, PARTIAL_STAGE_SHA256) or
                    partial_flash.read_bytes()[16 + 0x680000:16 + 0x1000000] !=
                    partial_before[16 + 0x680000:16 + 0x1000000]):
                raise RuntimeError("partially written stage was not refused unchanged")
            prefix_bytes = size // 2
            if prefix_bytes % 4:
                raise RuntimeError("resume test prefix is not word aligned")
            prefix = bytearray(original)
            prefix[16 + address:16 + address + prefix_bytes] = region[:prefix_bytes]
            prefix_flash = output / "prefix-stage.flash"
            prefix_flash.write_bytes(prefix)
            prefix_state = output / "prefix-stage-sent.state"
            run(output / "prefix-stage-send.txt", str(sender), str(bundle),
                str(prefix_flash), str(program), "INSTALL", str(prefix_state))
            prefix_before = prefix_flash.read_bytes()
            prefix_screen = output / "prefix-stage.png"
            prefix_report = run(output / "prefix-stage.txt", str(cli), "run",
                                str(bundle), "--flash-file", str(prefix_flash),
                                "--load-state", str(prefix_state), "--keys", KEYS,
                                "--max-cycles", "650000000",
                                "--screenshot", str(prefix_screen))
            prefix_after = prefix_flash.read_bytes()
            if ("resets: 0" not in prefix_report or
                    not screenshot_matches(prefix_screen, INSTALL_SHA256) or
                    prefix_after[16 + address:16 + address + size] != region or
                    prefix_after[16 + 0x680000:16 + address] !=
                    prefix_before[16 + 0x680000:16 + address] or
                    prefix_after[16 + address + size:16 + 0x1000000] !=
                    prefix_before[16 + address + size:16 + 0x1000000]):
                raise RuntimeError("word-aligned stage prefix did not resume safely")

    installed = flash.read_bytes()
    image = manifest["image"]
    image_vma = int(image["image_vma"], 16)
    if (hashlib.sha256(installed[16 + image_vma:16 + image_vma + image["image_bytes"]]).hexdigest() !=
            manifest["image_sha256"] or
            installed[16 + header + 44:16 + 0x1000000] !=
            original[16 + header + 44:16 + 0x1000000]):
        raise RuntimeError("finished image or preexisting archived programs changed")
    cold_state = output / "cold.state"
    cold = run(output / "cold.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--max-cycles", "700000000",
               "--save-state", str(cold_state), "--screenshot", str(output / "cold.png"))
    if ("resets: 0" not in cold or
            not screenshot_matches(output / "cold.png", HOME_SHA256) or
            launcher_pointer(cli, bundle, flash, cold_state) != record):
        raise RuntimeError("staged unsigned App did not register after cold boot")
    opened = run(output / "open.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(cold_state),
                 "--keys", "down down down down enter wait=300",
                 "--max-cycles", "300000000", "--screenshot", str(output / "open.png"))
    if ("resets: 0" not in opened or
            not screenshot_matches(output / "open.png", args.expected_open_sha256)):
        raise RuntimeError("staged unsigned App did not open")
    if args.expected_menu_sha256:
        menu = run(output / "menu.txt", str(cli), "run", str(bundle),
                   "--flash-file", str(flash), "--load-state", str(cold_state),
                   "--keys", "down down down down enter wait=500 enter wait=500",
                   "--max-cycles", "500000000", "--screenshot", str(output / "menu.png"))
        if ("resets: 0" not in menu or
                not screenshot_matches(output / "menu.png", args.expected_menu_sha256)):
            raise RuntimeError("staged unsigned App menu differs from expected screen")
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
        raise RuntimeError("guest Reset RAM did not preserve the staged App")
    reset_home = output / "reset-home.state"
    run(output / "reset-home.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(reset_state),
        "--keys", "enter wait=300", "--max-cycles", "300000000",
        "--save-state", str(reset_home), "--screenshot", str(output / "reset-home.png"))
    if (not screenshot_matches(output / "reset-home.png", HOME_SHA256) or
            launcher_pointer(cli, bundle, flash, reset_home) != record):
        raise RuntimeError("staged App did not register after guest Reset RAM")
    reopened = run(output / "reset-open.txt", str(cli), "run", str(bundle),
                   "--flash-file", str(flash), "--load-state", str(reset_home),
                   "--keys", "down down down down enter wait=300",
                   "--max-cycles", "300000000",
                   "--screenshot", str(output / "reset-open.png"))
    if ("resets: 1 " not in reopened or
            not screenshot_matches(output / "reset-open.png", args.expected_open_sha256)):
        raise RuntimeError("staged App did not reopen after guest Reset RAM")
    if args.expected_menu_sha256:
        reset_menu = run(output / "reset-menu.txt", str(cli), "run", str(bundle),
                         "--flash-file", str(flash), "--load-state", str(reset_home),
                         "--keys", "down down down down enter wait=500 enter wait=500",
                         "--max-cycles", "500000000",
                         "--screenshot", str(output / "reset-menu.png"))
        if ("resets: 1 " not in reset_menu or
                not screenshot_matches(output / "reset-menu.png", args.expected_menu_sha256)):
            raise RuntimeError("staged unsigned App menu changed after guest Reset RAM")
    result = {"stages_executed": completed, "holder_size": manifest["holder_size"],
              "body_size": image.get("body_size"), "app_record_vma": f"0x{record:08x}",
              "image_sha256": manifest["image_sha256"],
              "cold_boot_and_reset_ram_opened_app": True,
              "menu_matches_expected_before_and_after_reset": bool(args.expected_menu_sha256),
              "missing_data_stage_refused_before_boot_record_write": True,
              "completed_data_stage_reran_without_flash_changes": True,
              "partial_data_stage_refused_without_flash_changes": True,
              "word_aligned_prefix_stage_resumed_without_other_flash_changes": True,
              "preexisting_programs_preserved": True,
              "signed_images_preserved": True,
              "evidence_dir": str(output),
              "app_source": manifest["app_source"],
              "scope": "disposable emulator flash only; no hardware write"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
