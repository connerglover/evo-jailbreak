"""Exercise a banked 1,020-byte EVOP save on disposable emulator flash."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import zlib

from PIL import Image

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from evo_sdk import build
from probe_evop_runner import boot, launch
from validate_archive_wrap import HOME_SHA256, run
from validate_evop_archive_replace import compact
from validate_evop_save import check, expected_record
from validate_ram_reset_menu import SCREENS


DEFAULT_FLASH = ROOT / ".build/resident-gc-final-gc-h93hjir2/working.flash"
SIGNED = slice(16 + 0x380000, 16 + 0x680000)
ARCHIVE = slice(16 + 0x680000, 16 + 0x1000000)
MAX_BYTES = 1020
FIRST = bytes((index ^ 0x5a) & 255 for index in range(MAX_BYTES))
SECOND = bytes((index ^ 0xa5) & 255 for index in range(MAX_BYTES))
SHORT = bytes((index ^ 0x3c) & 255 for index in range(513))


def expect_color(image, rgb: tuple[int, int, int], label: str) -> None:
    if image.getpixel((100, 100)) != rgb:
        raise RuntimeError(f"{label}: blob read returned the wrong value")


def root(bank: int, value: bytes) -> bytes:
    return b"EVB1" + bytes((bank,)) + len(value).to_bytes(2, "little") + \
           zlib.crc32(value).to_bytes(4, "little")


def reset_ram(output: Path, cli: Path, bundle: Path, flash: Path) -> Path:
    """Drive the OS Reset RAM menu on the disposable guest flash."""
    original = flash.read_bytes()
    boot(output, "reset-cold", cli, bundle, flash)
    stages = (
        ("memory", "reset-cold", "wait=2500 2nd toggle wait=500", 850000000, 0),
        ("reset_menu", "memory", "7 wait=500", 300000000, 0),
        ("confirm", "reset_menu", "1 wait=500", 300000000, 0),
        ("cleared", "confirm", "2 wait=1000", 600000000, 1),
        ("home", "cleared", "enter wait=300", 300000000, 1),
    )
    for label, previous, keys, cycles, resets in stages:
        state = output / f"reset-{label}.state"
        screen = output / f"reset-{label}.png"
        previous_state = (output / "reset-cold.state" if previous == "reset-cold"
                          else output / f"reset-{previous}.state")
        report = run(output / f"reset-{label}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(previous_state),
                     "--keys", keys, "--max-cycles", str(cycles),
                     "--save-state", str(state), "--screenshot", str(screen))
        expected = HOME_SHA256 if label == "home" else SCREENS[label]
        if (f"resets: {resets} " not in report or
                hashlib.sha256(screen.read_bytes()).hexdigest() != expected):
            raise RuntimeError(f"OS Reset RAM {label} stage changed")
    if flash.read_bytes()[SIGNED] != original[SIGNED] or \
            flash.read_bytes()[ARCHIVE] != original[ARCHIVE]:
        raise RuntimeError("OS Reset RAM changed Archive or signed images")
    return output / "reset-home.state"


def launch_after_reset(output: Path, label: str, cli: Path, bundle: Path,
                       flash: Path, state: Path, keys: str) -> Image.Image:
    screen = output / f"{label}.png"
    report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(state),
                 "--keys", keys, "--max-cycles", "400000000",
                 "--save-state", str(output / f"{label}.state"),
                 "--screenshot", str(screen))
    if "resets: 1 " not in report:
        raise RuntimeError("post-Reset RAM launch caused another guest reset")
    return Image.open(screen).convert("RGB")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed-flash", type=Path, default=DEFAULT_FLASH)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-save-blob-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(args.installed_flash, flash)
    signed = flash.read_bytes()[SIGNED]
    project = output / "project"
    shutil.copytree(ROOT / "sdk/examples/archive_blob_save_project", project)
    built = build(project, linked=True)
    if built["libraries"] != ["archive_blob_save"]:
        raise RuntimeError("SDK project did not link the blob save library")
    carrier = project / "build/BLBAPP.py"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(carrier), "BLBAPP", str(output / "sent.state"), "--archive")
    home = boot(output, "home", cli, bundle, flash)
    expect_color(launch(output, "first", cli, bundle, flash, home,
                        "down down down down enter wait=300"),
                 (0, 255, 0), "first full bank")
    first = flash.read_bytes()
    for chunk in range(4):
        check(first, f"BLBA{chr(65 + chunk)}A", 1,
              FIRST[chunk * 255:(chunk + 1) * 255])
    check(first, "BLBMA", 1, root(0, FIRST))

    # Keep the EVS1 chunk checksum valid while changing its value. The blob
    # root CRC must reject the assembled value without touching the caller's
    # destination or changing flash on a read.
    corrupt_flash = output / "corrupt.flash"
    corrupt = bytearray(first)
    damaged = bytes((FIRST[0] ^ 1,)) + FIRST[1:255]
    damaged_data, damaged_header, _ = expected_record("BLBAAA", 1, damaged)
    chunk_entry = next(entry for entry in entries(corrupt)
                       if entry.name == "BLBAAA" and entry.status == 255)
    if (len(damaged_data) != chunk_entry.length or
            corrupt[16 + chunk_entry.header:16 + chunk_entry.header + 44] !=
            damaged_header):
        raise RuntimeError("corrupt-control chunk shape changed")
    corrupt[16 + chunk_entry.data:16 + chunk_entry.header] = damaged_data
    corrupt_flash.write_bytes(corrupt)
    corrupt_home = boot(output, "corrupt-home", cli, bundle, corrupt_flash)
    expect_color(launch(output, "corrupt-open", cli, bundle,
                        corrupt_flash, corrupt_home,
                        "down down down down enter wait=300"),
                 (255, 0, 0), "root CRC conflict")
    corrupt_after = corrupt_flash.read_bytes()
    if (corrupt_after[ARCHIVE] != corrupt[ARCHIVE] or
            corrupt_after[SIGNED] != corrupt[SIGNED]):
        raise RuntimeError("corrupt blob read changed Archive or signed images")

    # Keep the EVS1 record valid while changing the blob root format marker.
    # An unknown version must fail closed without changing Archive on read.
    version_flash = output / "unknown-version.flash"
    unknown = bytearray(first)
    version_data, version_header, _ = expected_record(
        "BLBMA", 1, b"EVB2" + root(0, FIRST)[4:])
    root_entry = next(entry for entry in entries(unknown)
                      if entry.name == "BLBMA" and entry.status == 255)
    if (len(version_data) != root_entry.length or
            unknown[16 + root_entry.header:16 + root_entry.header + 44] !=
            version_header):
        raise RuntimeError("unknown-version root shape changed")
    unknown[16 + root_entry.data:16 + root_entry.header] = version_data
    version_flash.write_bytes(unknown)
    version_home = boot(output, "unknown-version-home", cli, bundle,
                        version_flash)
    expect_color(launch(output, "unknown-version-open", cli, bundle,
                        version_flash, version_home,
                        "down down down down enter wait=300"),
                 (255, 0, 0), "unsupported blob format version")
    version_after = version_flash.read_bytes()
    if (version_after[ARCHIVE] != unknown[ARCHIVE] or
            version_after[SIGNED] != unknown[SIGNED]):
        raise RuntimeError("unsupported-version read changed flash")

    # Model interruption after the first inactive-bank chunk but before the
    # root publication. A cold boot must still select the complete old bank;
    # the next guest write must finish the same new bank without conflict.
    interrupted_flash = output / "interrupted.flash"
    staged = bytearray(first)
    free = entries(staged)[-1].data - 44
    chunk_data, chunk_header, _ = expected_record("BLBBAA", 1, SECOND[:255])
    start = free - len(chunk_data)
    if staged[16 + start:16 + free + 44] != \
            b"\xff" * (len(chunk_data) + 44):
        raise RuntimeError("interrupted chunk target is not erased")
    staged[16 + start:16 + free] = chunk_data
    staged[16 + free:16 + free + 44] = chunk_header
    interrupted_flash.write_bytes(staged)
    check(staged, "BLBBAA", 1, SECOND[:255])
    interrupted_home = boot(output, "interrupted-home", cli, bundle,
                            interrupted_flash)
    expect_color(launch(output, "interrupted-open", cli, bundle,
                        interrupted_flash, interrupted_home,
                        "down down down down enter wait=300"),
                 (0, 255, 0), "old bank after interrupted new chunk")
    if interrupted_flash.read_bytes()[SIGNED] != signed:
        raise RuntimeError("interrupted-bank read changed signed images")
    expect_color(launch(output, "interrupted-resume", cli, bundle,
                        interrupted_flash, output / "interrupted-open.state",
                        "up wait=300"),
                 (0, 255, 255), "resume inactive-bank update")
    check(interrupted_flash.read_bytes(), "BLBMB", 2, root(1, SECOND))

    cold = boot(output, "cold", cli, bundle, flash)
    expect_color(launch(output, "cold-open", cli, bundle, flash, cold,
                        "down down down down enter wait=300"),
                 (0, 255, 0), "cold full-bank read")
    expect_color(launch(output, "update", cli, bundle, flash,
                        output / "cold-open.state", "up wait=300"),
                 (0, 255, 255), "second full bank")
    second = flash.read_bytes()
    for chunk in range(4):
        check(second, f"BLBB{chr(65 + chunk)}A", 1,
              SECOND[chunk * 255:(chunk + 1) * 255])
    check(second, "BLBMB", 2, root(1, SECOND))
    compact(output, "blob", cli, bundle, flash, output / "update.state")
    gc_home = boot(output, "gc-home", cli, bundle, flash)
    expect_color(launch(output, "gc-open", cli, bundle, flash, gc_home,
                        "down down down down enter wait=300"),
                 (0, 255, 255), "post-GC full-bank read")
    expect_color(launch(output, "short-update", cli, bundle, flash,
                        output / "gc-open.state", "down wait=300"),
                 (255, 255, 0), "shorter bank update")
    after = flash.read_bytes()
    check(after, "BLBMA", 3, root(0, SHORT))
    for chunk in range(3):
        check(after, f"BLBA{chr(65 + chunk)}B", 2,
              SHORT[chunk * 255:(chunk + 1) * 255])
    check(after, "BLBADA", 1, FIRST[765:1020])
    if after[SIGNED] != signed:
        raise RuntimeError("blob save changed signed images")
    reset_home = reset_ram(output, cli, bundle, flash)
    expect_color(launch_after_reset(output, "reset-open", cli, bundle, flash,
                                    reset_home,
                                    "down down down down enter wait=300"),
                 (255, 255, 0), "post-Reset RAM short bank")
    expect_color(launch_after_reset(output, "empty-update", cli, bundle,
                                    flash, output / "reset-open.state",
                                    "up wait=300"),
                 (0, 0, 255), "zero-byte boundary update")
    check(flash.read_bytes(), "BLBMB", 4, root(1, b""))
    expect_color(launch_after_reset(output, "boundary-update", cli, bundle,
                                    flash, output / "empty-update.state",
                                    "up wait=300"),
                 (255, 0, 255), "256-byte boundary update")
    boundary = bytes((index ^ 0x22) & 255 for index in range(256))
    final = flash.read_bytes()
    check(final, "BLBMA", 5, root(0, boundary))
    check(final, "BLBAAA", 3, boundary[:255])
    check(final, "BLBABA", 3, boundary[255:])
    if flash.read_bytes()[SIGNED] != signed:
        raise RuntimeError("post-Reset RAM launch changed signed images")
    summary = {"saved_bytes": MAX_BYTES, "bank_switches": 2,
               "shorter_update_bytes": len(SHORT),
               "zero_and_256_byte_boundaries_after_reset_ram": True,
               "interrupted_inactive_bank_preserved_old_value": True,
               "interrupted_inactive_bank_resumed": True,
               "corrupt_chunk_refused_without_flash_change": True,
               "unknown_root_version_refused_without_flash_change": True,
               "cold_boot_post_gc_and_reset_ram_reads": True,
               "sdk_project_library": "archive_blob_save",
               "signed_images_unchanged": True,
               "program_image_bytes": built["code_bytes"],
               "scope": "disposable installed-hook emulator flash only",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
