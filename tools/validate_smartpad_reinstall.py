"""Retire and reinstall the ten-record SmartPad candidate in the emulator.

Starts from the earlier installed candidate. All flash writes are disposable
emulator writes; the physical calculator is never accessed by this script.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_layout_app_installer import build_installer
from validate_archive_wrap import HOME_SHA256, KEYS, run
from validate_hardware_layout_candidate import HARDWARE_LINE, HARDWARE_HEADER
from validate_layout_app_installer import (INSTALL_SHA256, RAM_CLEARED_SHA256,
                                           screenshot_matches)
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256
from validate_unsigned_archive_app import SMARTPAD_OPEN_SHA256, launcher_pointer


RETIRE_SCREEN_SHA256 = "99795404e6c43a2915178545adb8b6f45ca8de9a5c98ae89f70ea5ab03c38f42"
LAYOUT_SCREEN_SHA256 = "64b7521f41b82984f5add16435ecc298cf0c2105cebdc927aa5407b482cc54ab"
OLD_INSTALLER_SHA256 = "6fd42ff1cd68c9c4ba8ec5a48edd96fec1857cd74ab7a403a70bba6a5e893919"
FIXED_INSTALLER_SHA256 = "9149c17eebab3f8ddcc26e04562caa22e26e01cf8245436113af45ab562199f1"


def checked_screen(path: Path, expected: str) -> None:
    if not screenshot_matches(path, expected):
        raise RuntimeError(f"unexpected calculator screen: {path}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old_installed_evidence_dir", type=Path)
    parser.add_argument("--bundle", type=Path,
                        default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path,
                        default=ROOT.parent / "ti84evo-emu/target/release")
    args = parser.parse_args()
    bundle, target = args.bundle.resolve(), args.target.resolve()
    audit(bundle)
    source = args.old_installed_evidence_dir.resolve()
    prior = json.loads((source / "summary.json").read_text(encoding="utf-8"))
    if (prior["reported_hardware_line"] != HARDWARE_LINE or
            prior["installer_sha256"] != OLD_INSTALLER_SHA256):
        parser.error("source is not the original ten-record SmartPad installation")
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    output = Path(tempfile.mkdtemp(prefix="smartpad-reinstall-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(source / "working.flash", flash)
    before = flash.read_bytes()
    signed = before[16 + 0x380000:16 + 0x680000]
    retire_program = ROOT / "deliver/RetireSmartPad10.py"
    state = output / "retire-sent.state"
    run(output / "retire-send.txt", str(sender), str(bundle), str(flash),
        str(retire_program), "RETIRE", str(state))
    retire_report = run(output / "retire.txt", str(cli), "run", str(bundle),
                        "--flash-file", str(flash), "--load-state", str(state),
                        "--keys", KEYS, "--max-cycles", "650000000",
                        "--screenshot", str(output / "retire.png"))
    retired = flash.read_bytes()
    changes = [address for address in range(0x680000, 0x1000000)
               if before[16 + address] != retired[16 + address]]
    if ("resets: 0" not in retire_report or
            not screenshot_matches(output / "retire.png", RETIRE_SCREEN_SHA256) or
            changes != [0x00FC3970, 0x00FC3F9C] or
            any(before[16 + address] != 0xff or retired[16 + address] != 0
                for address in changes) or
            retired[16 + 0x380000:16 + 0x680000] != signed):
        raise RuntimeError("retire probe did not change exactly two status bytes")
    home_state = output / "retire-home.state"
    run(output / "retire-home.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--max-cycles", "700000000",
        "--save-state", str(home_state), "--screenshot", str(output / "retire-home.png"))
    checked_screen(output / "retire-home.png", HOME_SHA256)
    if launcher_pointer(cli, bundle, flash, home_state) != 0:
        raise RuntimeError("retired hook still registered an App")
    gc_state = output / "gc-menu.state"
    run(output / "gc-menu.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(home_state),
        "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
        "--max-cycles", "2400000000", "--save-state", str(gc_state),
        "--screenshot", str(output / "gc-menu.png"))
    checked_screen(output / "gc-menu.png", GC_MENU_SHA256)
    run(output / "gc-done.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(gc_state),
        "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
        "--screenshot", str(output / "gc-done.png"))
    checked_screen(output / "gc-done.png", GC_DONE_SHA256)
    compacted = flash.read_bytes()
    if (compacted[16 + 0x380000:16 + 0x680000] != signed or
            compacted[16 + 0x680000:16 + 0x1000000] ==
            retired[16 + 0x680000:16 + 0x1000000]):
        raise RuntimeError("GarbageCollect did not compact the retired Archive records")
    directory_flash = output / "directory.flash"
    shutil.copyfile(flash, directory_flash)
    directory = run(output / "directory.txt", str(sender), str(bundle),
                    str(directory_flash), str(output / "directory.cbor"),
                    "UNUSED", str(output / "directory.state"), "--app-directory")
    lines = directory.splitlines()
    if (any(lines.count(f"USER{index:04d} type=15 archived=true") != 1
            for index in range(10)) or
            "APPIMG type=15 archived=true" in lines or
            "BOOTMARK type=15 archived=true" in lines):
        raise RuntimeError("GarbageCollect did not preserve exactly ten user programs")
    diagnostic_flash = output / "diagnostic.flash"
    shutil.copyfile(flash, diagnostic_flash)
    diagnostic_state = output / "diagnostic.state"
    run(output / "diagnostic-send.txt", str(sender), str(bundle),
        str(diagnostic_flash), str(ROOT / "deliver/ArchiveLayout.py"),
        "ARCHLAY", str(diagnostic_state))
    run(output / "diagnostic.txt", str(cli), "run", str(bundle),
        "--flash-file", str(diagnostic_flash), "--load-state", str(diagnostic_state),
        "--keys", KEYS, "--max-cycles", "650000000",
        "--screenshot", str(output / "diagnostic.png"))
    checked_screen(output / "diagnostic.png", LAYOUT_SCREEN_SHA256)
    if (diagnostic_flash.read_bytes()[16 + 0x680000:16 + 0x1000000] !=
            compacted[16 + 0x680000:16 + 0x1000000]):
        raise RuntimeError("read-only diagnostic changed Archive")
    installer = output / "INSTALL.py"
    manifest = build_installer(HARDWARE_LINE, bundle, installer, stock_smartpad=True)
    if (manifest["installer_sha256"] != FIXED_INSTALLER_SHA256 or
            installer.read_bytes() != (ROOT / "deliver/SmartPadCandidate10Fixed.py").read_bytes()):
        raise RuntimeError("fixed candidate differs from checked-in calculator artifact")
    record = int(manifest["app_record_vma"], 16)
    install_state = output / "install-sent.state"
    run(output / "install-send.txt", str(sender), str(bundle), str(flash),
        str(installer), "INSTALL", str(install_state))
    install_report = run(output / "install.txt", str(cli), "run", str(bundle),
                         "--flash-file", str(flash), "--load-state", str(install_state),
                         "--keys", KEYS, "--max-cycles", "650000000",
                         "--screenshot", str(output / "install.png"))
    checked_screen(output / "install.png", INSTALL_SHA256)
    installed = flash.read_bytes()
    if ("resets: 0" not in install_report or
            installed[16 + HARDWARE_HEADER + 44:16 + 0x1000000] !=
            compacted[16 + HARDWARE_HEADER + 44:16 + 0x1000000] or
            installed[16 + 0x380000:16 + 0x680000] != signed):
        raise RuntimeError("corrected SmartPad installation changed protected bytes")
    cold_state = output / "cold.state"
    run(output / "cold.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--max-cycles", "700000000",
        "--save-state", str(cold_state), "--screenshot", str(output / "cold.png"))
    checked_screen(output / "cold.png", HOME_SHA256)
    if launcher_pointer(cli, bundle, flash, cold_state) != record:
        raise RuntimeError("corrected SmartPad did not register")
    quit_state = output / "quit.state"
    run(output / "quit.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(cold_state),
        "--keys", "down down down down enter wait=300 yequ wait=500",
        "--max-cycles", "420000000", "--save-state", str(quit_state),
        "--screenshot", str(output / "quit.png"))
    checked_screen(output / "quit.png", HOME_SHA256)
    run(output / "reopen.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(quit_state),
        "--keys", "down down down down enter wait=300",
        "--max-cycles", "300000000", "--screenshot", str(output / "reopen.png"))
    checked_screen(output / "reopen.png", SMARTPAD_OPEN_SHA256)
    reset_state = output / "reset.state"
    reset_report = run(output / "reset.txt", str(cli), "run", str(bundle),
                       "--flash-file", str(flash), "--load-state", str(cold_state),
                       "--keys", "2nd toggle wait=300 7 wait=300 1 wait=300 2 wait=1000",
                       "--max-cycles", "800000000", "--save-state", str(reset_state),
                       "--screenshot", str(output / "reset.png"))
    checked_screen(output / "reset.png", RAM_CLEARED_SHA256)
    if ("resets: 1 " not in reset_report or
            flash.read_bytes()[16 + 0x680000:16 + 0x1000000] !=
            installed[16 + 0x680000:16 + 0x1000000]):
        raise RuntimeError("corrected SmartPad did not survive Reset RAM")
    reset_home = output / "reset-home.state"
    run(output / "reset-home.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(reset_state),
        "--keys", "enter wait=300", "--max-cycles", "300000000",
        "--save-state", str(reset_home), "--screenshot", str(output / "reset-home.png"))
    run(output / "reset-open.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(reset_home),
        "--keys", "down down down down enter wait=300",
        "--max-cycles", "300000000", "--screenshot", str(output / "reset-open.png"))
    checked_screen(output / "reset-open.png", SMARTPAD_OPEN_SHA256)
    summary = {"retired_status_bytes": ["0x00fc3970", "0x00fc3f9c"],
               "ten_user_programs_preserved_after_gc": True,
               "restored_layout": HARDWARE_LINE,
               "fixed_installer_sha256": FIXED_INSTALLER_SHA256,
               "smartpad_reopened_after_exit_and_reset_ram": True,
               "signed_images_preserved": True,
               "evidence_dir": str(output),
               "scope": "disposable emulator flash only; physical update separate"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
