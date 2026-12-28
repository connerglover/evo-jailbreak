"""Validate an experimental two-child unsigned App hub on disposable flash.

The hub consumes one launcher slot. Its two complete unsigned child images are
invoked by callback; they do not receive separate OS launcher slots or tiles.
No physical calculator is accessed.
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
from build_multi_app_installer import build_hub
from probe_launcher_capacity import read_ram
from validate_archive_wrap import HOME_SHA256, KEYS, run
from validate_layout_gc_recovery import EASYDATA_MENU_SHA256, PYTHON_SCREEN_SHA256
from validate_layout_app_installer import RAM_CLEARED_SHA256, screenshot_matches
from validate_unsigned_archive_app import SMARTPAD_OPEN_SHA256


SELECTED_SHA256 = "f31ba721cbae5c231a878c4b659978c04843fb1805fe2c4ef4b7ad64d9df3cb0"
HUB_INSTALL_SHA256 = "d017da369b84c0217311b3b650949c586cb8f9d1f71010d70fc50d79ff02710e"
HUB_SHA256 = "0b52343abc3c4370373a49e7bafad820ba05d6f6a726eeba3161209a88777b68"
CHILD_SHA256 = (
    "b80f44c8aab9d7d8dc28a155b20327e1b13ffd2b049a9803e72a469d20497ca0",
    "0783a02ddb8797bd2f144874d7dd0be90fc92e2fe72f5eb51faf09918edd77f1",
)


def screen_run(output: Path, label: str, cli: Path, bundle: Path,
               base_flash: Path, state: Path, keys: str, expected: str,
               *, max_cycles: int = 420000000, save_state: bool = False,
               expected_resets: int = 0) -> Path:
    flash = output / f"{label}.flash"
    shutil.copyfile(base_flash, flash)
    screen = output / f"{label}.png"
    command = [str(cli), "run", str(bundle), "--flash-file", str(flash),
               "--load-state", str(state), "--keys", keys,
               "--max-cycles", str(max_cycles), "--screenshot", str(screen)]
    if save_state:
        command += ["--save-state", str(output / f"{label}.state")]
    report = run(output / f"{label}.txt", *command)
    if ("stop: cycle-limit" not in report or
            f"resets: {expected_resets} " not in report or
            not screenshot_matches(screen, expected)):
        raise RuntimeError(f"unexpected {label} screen or guest stop")
    return flash


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prefilled_evidence_dir", type=Path)
    parser.add_argument("--stock-smartpad-child", action="store_true")
    parser.add_argument("--bundle", type=Path, default=ROOT /
                        "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path, default=ROOT.parent /
                        "ti84evo-emu/target/release")
    args = parser.parse_args()
    bundle = args.bundle.resolve()
    target = args.target.resolve()
    firmware = audit(bundle)
    fixture = args.prefilled_evidence_dir.resolve()
    prior = json.loads((fixture / "summary.json").read_text(encoding="utf-8"))
    if prior["preexisting_archive_programs"] != ["USERKEEP", "USERNEXT", "USERTHRD"]:
        parser.error("expected the three-program Archive fixture")
    header = int(prior["shifted_holder_header_vma"], 16)
    line = f"ARCHIVE 42 0 3 {header}"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    if not (cli.is_file() and sender.is_file()):
        parser.error("emulator CLI or sender is missing")
    output = Path(tempfile.mkdtemp(prefix="multi-app-validator-", dir=ROOT / ".build"))
    program = output / "HUBINS.py"
    manifest = build_hub(line, bundle, program,
                         stock_smartpad_child=args.stock_smartpad_child)
    expected_child_screens = (CHILD_SHA256[0],
                              SMARTPAD_OPEN_SHA256 if args.stock_smartpad_child
                              else CHILD_SHA256[1])
    flash = output / "working.flash"
    shutil.copyfile(fixture / "user-programs.flash", flash)
    original = flash.read_bytes()
    holder_start = int(manifest["holder_start_vma"], 16)
    boot_start = int(manifest["boot_start_vma"], 16)
    if original[16 + boot_start:16 + header + 44] != b"\xff" * (header + 44 - boot_start):
        raise RuntimeError("hub target is not erased in the fixture")
    sent = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(program), "HUBINS", str(sent))
    install = run(output / "install.txt", str(cli), "run", str(bundle),
                  "--flash-file", str(flash), "--load-state", str(sent),
                  "--keys", KEYS, "--max-cycles", "650000000",
                  "--screenshot", str(output / "install.png"))
    installed = flash.read_bytes()
    if ("resets: 0" not in install or
            not screenshot_matches(output / "install.png", HUB_INSTALL_SHA256) or
            installed[16 + header + 44:16 + 0x1000000] !=
            original[16 + header + 44:16 + 0x1000000] or
            installed[16 + 0x380000:16 + 0x680000] !=
            original[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("hub install changed signed images or existing programs")
    images = [manifest["image_manifest"], *manifest["child_images"]]
    for index, image in enumerate(images):
        start = int(image["image_vma"], 16)
        end = start + image["image_bytes"]
        expected_image_hash = (manifest["image_sha256"] if index == 0 else
                               manifest["embedded_images"][index - 1]["sha256"])
        if (image["signature_tlv_present"] or
                hashlib.sha256(installed[16 + start:16 + end]).hexdigest() !=
                expected_image_hash):
            raise RuntimeError("hub or child image digest or signature state changed")
    cold_state = output / "cold.state"
    cold = run(output / "cold.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--max-cycles", "700000000",
               "--save-state", str(cold_state),
               "--screenshot", str(output / "cold.png"))
    if "resets: 0" not in cold or not screenshot_matches(output / "cold.png", HOME_SHA256):
        raise RuntimeError("hub did not cold boot to Home")
    ram = read_ram(cli, bundle, flash, cold_state)
    slots = struct.unpack("<9I", ram["launchers"])
    record = int(manifest["app_record_vma"], 16)
    if (slots[0] != record or
            any(slots[item["index"]] != int(item["record"], 16)
                for item in firmware["records"])):
        raise RuntimeError("hub displaced a signed App or failed to register")
    screen_run(output, "selected", cli, bundle, flash, cold_state,
               "down down down down wait=300", SELECTED_SHA256)
    screen_run(output, "hub-open", cli, bundle, flash, cold_state,
               "down down down down enter wait=300", HUB_SHA256)
    screen_run(output, "stock-easydata", cli, bundle, flash, cold_state,
               "down down down right enter wait=500 enter wait=500",
               EASYDATA_MENU_SHA256, max_cycles=500000000)
    python_flash = output / "python.flash"
    shutil.copyfile(flash, python_flash)
    python_source = output / "TRIVIAL.py"
    python_source.write_bytes(b"print(123)")
    python_state = output / "python-sent.state"
    run(output / "python-send.txt", str(sender), str(bundle), str(python_flash),
        str(python_source), "TRIVIAL", str(python_state))
    python_report = run(output / "python.txt", str(cli), "run", str(bundle),
                        "--flash-file", str(python_flash), "--load-state",
                        str(python_state), "--keys", KEYS,
                        "--max-cycles", "650000000",
                        "--screenshot", str(output / "python.png"))
    if ("resets: 0" not in python_report or
            not screenshot_matches(output / "python.png", PYTHON_SCREEN_SHA256) or
            python_flash.read_bytes()[16 + 0x680000:16 + 0x1000000] !=
            installed[16 + 0x680000:16 + 0x1000000]):
        raise RuntimeError("ordinary Python program failed or changed the hub Archive")
    for index, key in enumerate(("up", "down")):
        keys = f"down down down down enter wait=300 {key} wait=300"
        screen_run(output, f"child-{key}", cli, bundle, flash, cold_state,
                   keys, expected_child_screens[index])
        callback = int(images[index + 1]["callback_vma"], 16) & ~1
        breakpoint_flash = output / f"break-{key}.flash"
        shutil.copyfile(flash, breakpoint_flash)
        breakpoint = run(output / f"break-{key}.txt", str(cli), "run", str(bundle),
                         "--flash-file", str(breakpoint_flash), "--load-state",
                         str(cold_state), "--keys", keys, "--break", f"{callback:08x}",
                         "--max-cycles", "420000000")
        if f"stop: breakpoint pc=0x{callback:08x}" not in breakpoint:
            raise RuntimeError(f"{key} did not reach its child image callback")
        quit_flash = screen_run(output, f"quit-{key}", cli, bundle, flash,
                                cold_state, keys + " yequ wait=500", HOME_SHA256,
                                max_cycles=550000000, save_state=True)
        screen_run(output, f"reopen-{key}", cli, bundle, quit_flash,
                   output / f"quit-{key}.state", keys,
                   expected_child_screens[index])
    reset_flash = output / "reset.flash"
    shutil.copyfile(flash, reset_flash)
    reset_state = output / "reset.state"
    reset = run(output / "reset.txt", str(cli), "run", str(bundle),
                "--flash-file", str(reset_flash), "--load-state", str(cold_state),
                "--keys", "2nd toggle wait=300 7 wait=300 1 wait=300 2 wait=1000",
                "--max-cycles", "800000000", "--save-state", str(reset_state),
                "--screenshot", str(output / "reset.png"))
    if ("resets: 1 " not in reset or
            not screenshot_matches(output / "reset.png", RAM_CLEARED_SHA256) or
            reset_flash.read_bytes()[16 + 0x680000:16 + 0x1000000] !=
            installed[16 + 0x680000:16 + 0x1000000] or
            reset_flash.read_bytes()[16 + 0x380000:16 + 0x680000] !=
            installed[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("guest Reset RAM changed the Archive hub")
    reset_home = output / "reset-home.state"
    run(output / "reset-home.txt", str(cli), "run", str(bundle),
        "--flash-file", str(reset_flash), "--load-state", str(reset_state),
        "--keys", "enter wait=300", "--max-cycles", "300000000",
        "--save-state", str(reset_home),
        "--screenshot", str(output / "reset-home.png"))
    if not screenshot_matches(output / "reset-home.png", HOME_SHA256):
        raise RuntimeError("hub did not return Home after Reset RAM")
    for index, key in enumerate(("up", "down")):
        screen_run(output, f"reset-child-{key}", cli, bundle, reset_flash,
                   reset_home, f"down down down down enter wait=300 {key} wait=300",
                   expected_child_screens[index], expected_resets=1)
    screen_run(output, "reset-stock-easydata", cli, bundle, reset_flash,
               reset_home, "down down down right enter wait=500 enter wait=500",
               EASYDATA_MENU_SHA256, max_cycles=500000000, expected_resets=1)
    deleted_flash = output / "deleted-older-program.flash"
    shutil.copyfile(flash, deleted_flash)
    run(output / "delete-older-program.txt", str(sender), str(bundle),
        str(deleted_flash), "UNUSED", "USERNEXT",
        str(output / "delete-older-program.state"), "--delete-python")
    after_delete = deleted_flash.read_bytes()
    archive_changes = [address for address in range(0x680000, 0x1000000)
                       if installed[16 + address] != after_delete[16 + address]]
    if (archive_changes != [0x00ffff68] or
            installed[16 + 0x00ffff68] != 0xff or
            after_delete[16 + 0x00ffff68] != 0 or
            after_delete[16 + 0x380000:16 + 0x680000] !=
            installed[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("deletion of the older program changed unexpected flash bytes")
    deleted_state = output / "deleted-older-program-home.state"
    deleted_screen = output / "deleted-older-program-home.png"
    deleted_boot = run(output / "deleted-older-program-home.txt", str(cli),
                       "run", str(bundle), "--flash-file", str(deleted_flash),
                       "--max-cycles", "700000000", "--save-state",
                       str(deleted_state), "--screenshot", str(deleted_screen))
    if ("resets: 0 " not in deleted_boot or
            not screenshot_matches(deleted_screen, HOME_SHA256) or
            struct.unpack("<9I", read_ram(cli, bundle, deleted_flash,
                                            deleted_state)["launchers"])[0] != record):
        raise RuntimeError("hub failed to register after an older program was deleted")
    for index, key in enumerate(("up", "down")):
        screen_run(output, f"deleted-child-{key}", cli, bundle, deleted_flash,
                   deleted_state,
                   f"down down down down enter wait=300 {key} wait=300",
                   expected_child_screens[index])
    result = {"hub_record_vma": f"0x{record:08x}",
              "hub_installer_sha256": manifest["installer_sha256"],
              "children": [{"name": image.get("name", image.get("source_stock_app")),
                            "callback_vma": image["callback_vma"],
                            "signature_tlv_present": image["signature_tlv_present"]}
                           for image in manifest["child_images"]],
              "both_child_callbacks_reached": True,
              "both_child_screens_reproduced_after_reset_ram": True,
              "both_children_quit_to_home": True,
              "both_children_reopened_after_exit": True,
              "hub_reopened_after_child_exit": True,
              "signed_launchers_and_images_preserved": True,
              "stock_easydata_menu_preserved_before_and_after_reset": True,
              "ordinary_python_program_runs_with_hub": True,
              "guest_deleted_older_program_then_both_children_open": True,
              "preexisting_archive_programs_preserved": True,
              "evidence_dir": str(output),
              "scope": "two embedded unsigned images via one hub; disposable emulator flash only"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
