"""Model the retired hardware AppVar and three-record recovery in emulator.

The nine live variables are synthetic programs with the observed aggregate
Archive layout. The 544-byte retired AppVar is the verified hardware export.
Only disposable emulator flash is changed.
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
from build_layout_app_installer import build_installer
from validate_archive_wrap import HOME_SHA256, KEYS, run
from validate_layout_app_installer import INSTALL_SHA256, RAM_CLEARED_SHA256, screenshot_matches
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256
from validate_unsigned_archive_app import SMARTPAD_OPEN_SHA256, launcher_pointer


OLD_HEADER = 0x00FC41B8
NEXT_HEADER = 0x00FC3F98
BOOT_START = 0x00FC376C
HARDWARE_LAYOUT_AFTER_GC = "ARCHIVE 42 0 9 16531896"
RECORD_SHA256 = "02d6e5bcebbe15f58778063837dff973bacb154ba7a00e95a08f78b7e2ce3ec3"


def checked_screen(path: Path, expected: str, label: str) -> None:
    if not screenshot_matches(path, expected):
        raise RuntimeError(f"{label} screen differs: {path}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path,
                        default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path,
                        default=ROOT.parent / "ti84evo-emu/target/release")
    parser.add_argument("--record", type=Path,
                        default=ROOT / ".build/hardware-retired-record-2026-12-27/record.bin")
    parser.add_argument("--old-installed", type=Path,
                        default=ROOT / ".build/hardware-layout-candidate-s1csoo5t/working.flash")
    args = parser.parse_args()
    bundle, target = args.bundle.resolve(), args.target.resolve()
    audit(bundle)
    record = args.record.read_bytes()
    if len(record) != 544 or hashlib.sha256(record).hexdigest() != RECORD_SHA256:
        raise ValueError("hardware AppVar copy differs from checked fingerprint")
    old_flash = args.old_installed.read_bytes()
    if (old_flash[16 + 0x00FC3970] != 0xFF or
            old_flash[16 + 0x00FC3F9C] != 0xFF):
        raise ValueError("source candidate records are not active")
    output = Path(tempfile.mkdtemp(prefix="hardware-appvar-recovery-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    run(output / "provision.txt", str(cli), "provision", str(bundle),
        "--flash-file", str(flash))
    pristine = flash.read_bytes()
    cursor = 0x00FFFFD4
    program_sizes = [27000] * 8 + [28558]
    for index, size in enumerate(program_sizes):
        name = f"USER{index:04d}"
        program = output / f"{name}.py"
        program.write_bytes((f"# {name}\n".encode() + b"X" * size)[:size])
        run(output / f"send-{name}.txt", str(sender), str(bundle), str(flash),
            str(program), name, str(output / f"send-{name}.state"), "--archive")
        current = flash.read_bytes()
        if current[16 + cursor:16 + cursor + 4] != b"2TE#":
            raise RuntimeError(f"guest did not archive {name} at {cursor:#x}")
        length = struct.unpack_from("<I", current, 16 + cursor + 16)[0]
        if length != size + 34:
            raise RuntimeError(f"{name} record size changed: {length}")
        cursor -= ((length + 3) & ~3) + 44
    if cursor != OLD_HEADER:
        raise RuntimeError(f"nine records ended at {cursor:#x}, expected {OLD_HEADER:#x}")
    live = flash.read_bytes()
    signed = live[16 + 0x380000:16 + 0x680000]
    if signed != pristine[16 + 0x380000:16 + 0x680000]:
        raise RuntimeError("archiving synthetic live programs changed signed images")
    if live[16 + BOOT_START:16 + OLD_HEADER + 44] != b"\xff" * (OLD_HEADER + 44 - BOOT_START):
        raise RuntimeError("retired-record fixture target is occupied")
    retired = bytearray(live)
    retired[16 + OLD_HEADER - 500:16 + OLD_HEADER + 44] = record
    retired[16 + BOOT_START:16 + NEXT_HEADER + 44] = old_flash[
        16 + BOOT_START:16 + NEXT_HEADER + 44]
    retired[16 + 0x00FC3970] = 0
    retired[16 + 0x00FC3F9C] = 0
    flash.write_bytes(retired)
    cold_state = output / "retired-home.state"
    cold = run(output / "retired-home.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--max-cycles", "700000000",
               "--save-state", str(cold_state), "--screenshot", str(output / "retired-home.png"))
    checked_screen(output / "retired-home.png", HOME_SHA256, "retired Home")
    if "resets: 0" not in cold or launcher_pointer(cli, bundle, flash, cold_state) != 0:
        raise RuntimeError("retired layout did not boot stock Home")
    gc_state = output / "gc-menu.state"
    run(output / "gc-menu.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(cold_state),
        "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
        "--max-cycles", "2400000000", "--save-state", str(gc_state),
        "--screenshot", str(output / "gc-menu.png"))
    checked_screen(output / "gc-menu.png", GC_MENU_SHA256, "GarbageCollect menu")
    run(output / "gc-done.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(gc_state),
        "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
        "--screenshot", str(output / "gc-done.png"))
    checked_screen(output / "gc-done.png", GC_DONE_SHA256, "GarbageCollect Done")
    compacted = flash.read_bytes()
    if (compacted[16 + 0x380000:16 + 0x680000] != signed or
            compacted[16 + OLD_HEADER:16 + OLD_HEADER + 4] != b"\xff" * 4):
        raise RuntimeError("compaction changed signed images or failed to clear old header")
    directory_flash = output / "directory.flash"
    shutil.copyfile(flash, directory_flash)
    directory = run(output / "directory.txt", str(sender), str(bundle),
                    str(directory_flash), str(output / "directory.cbor"),
                    "UNUSED", str(output / "directory.state"), "--app-directory")
    lines = directory.splitlines()
    if any(lines.count(f"USER{index:04d} type=15 archived=true") != 1 for index in range(9)):
        raise RuntimeError("compaction did not preserve all nine live user records")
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
    if diagnostic_flash.read_bytes()[16 + 0x680000:16 + 0x1000000] != compacted[16 + 0x680000:16 + 0x1000000]:
        raise RuntimeError("read-only layout scan changed Archive")
    installer = output / "SmartPadCandidate9Fixed.py"
    manifest = build_installer(HARDWARE_LAYOUT_AFTER_GC, bundle, installer,
                               stock_smartpad=True)
    app_record = int(manifest["app_record_vma"], 16)
    install_state = output / "install-sent.state"
    run(output / "install-send.txt", str(sender), str(bundle), str(flash),
        str(installer), "INSTALL", str(install_state))
    install = run(output / "install.txt", str(cli), "run", str(bundle),
                  "--flash-file", str(flash), "--load-state", str(install_state),
                  "--keys", KEYS, "--max-cycles", "650000000",
                  "--screenshot", str(output / "install.png"))
    checked_screen(output / "install.png", INSTALL_SHA256, "install")
    installed = flash.read_bytes()
    if ("resets: 0" not in install or
            installed[16 + OLD_HEADER + 44:16 + 0x1000000] !=
            compacted[16 + OLD_HEADER + 44:16 + 0x1000000] or
            installed[16 + 0x380000:16 + 0x680000] != signed):
        raise RuntimeError("nine-record installer changed live or signed data")
    home_state = output / "installed-home.state"
    run(output / "installed-home.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--max-cycles", "700000000",
        "--save-state", str(home_state), "--screenshot", str(output / "installed-home.png"))
    checked_screen(output / "installed-home.png", HOME_SHA256, "installed Home")
    if launcher_pointer(cli, bundle, flash, home_state) != app_record:
        raise RuntimeError("nine-record unsigned SmartPad did not register")
    quit_state = output / "quit.state"
    run(output / "quit.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(home_state),
        "--keys", "down down down down enter wait=300 yequ wait=500",
        "--max-cycles", "420000000", "--save-state", str(quit_state),
        "--screenshot", str(output / "quit.png"))
    checked_screen(output / "quit.png", HOME_SHA256, "quit Home")
    run(output / "reopen.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(quit_state),
        "--keys", "down down down down enter wait=300",
        "--max-cycles", "300000000", "--screenshot", str(output / "reopen.png"))
    checked_screen(output / "reopen.png", SMARTPAD_OPEN_SHA256, "reopened SmartPad")
    reset_state = output / "reset.state"
    reset = run(output / "reset.txt", str(cli), "run", str(bundle),
                "--flash-file", str(flash), "--load-state", str(home_state),
                "--keys", "2nd toggle wait=300 7 wait=300 1 wait=300 2 wait=1000",
                "--max-cycles", "800000000", "--save-state", str(reset_state),
                "--screenshot", str(output / "reset.png"))
    checked_screen(output / "reset.png", RAM_CLEARED_SHA256, "Reset RAM")
    if "resets: 1 " not in reset or flash.read_bytes()[16 + 0x680000:16 + 0x1000000] != installed[16 + 0x680000:16 + 0x1000000]:
        raise RuntimeError("nine-record App failed to survive Reset RAM")
    reset_home = output / "reset-home.state"
    run(output / "reset-home.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(reset_state),
        "--keys", "enter wait=300", "--max-cycles", "300000000",
        "--save-state", str(reset_home), "--screenshot", str(output / "reset-home.png"))
    run(output / "reset-open.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(reset_home),
        "--keys", "down down down down enter wait=300",
        "--max-cycles", "300000000", "--screenshot", str(output / "reset-open.png"))
    checked_screen(output / "reset-open.png", SMARTPAD_OPEN_SHA256, "post-reset SmartPad")
    summary = {"hardware_record_sha256": RECORD_SHA256,
               "nine_live_records_retained": True,
               "expected_post_gc_layout": HARDWARE_LAYOUT_AFTER_GC,
               "installer_sha256": manifest["installer_sha256"],
               "app_record_vma": manifest["app_record_vma"],
               "smartpad_reopens_after_exit_and_reset_ram": True,
               "signed_images_unchanged": True,
               "evidence_dir": str(output),
               "scope": "emulator; nine synthetic live programs and the real retired AppVar bytes"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
