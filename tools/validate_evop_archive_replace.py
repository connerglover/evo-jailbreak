"""Exercise interrupted two-name Archive replacement on disposable guest flash."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import tempfile

from archive_python_record import encode
from audit_launcher_registry import ROOT, audit
from evo_sdk import build as build_project
from probe_current_icon_gc import records
from probe_evop_archive_record import (GC_DONE_PIXELS, GC_MENU_PIXELS,
                                       screen_pixels)
from probe_evop_runner import boot, launch
from validate_archive_wrap import run


SOURCE_FLASH = ROOT / ".build/resident-gc-final-gc-h93hjir2/working.flash"
OLD_DATA, OLD_HEADER = encode("EVSAVA", b"#EVOP SAVE 1\n  ")
NEW_DATA, NEW_HEADER = encode("EVSAVB", b"#EVOP SAVE 2\n  ")
ARCHIVE = slice(16 + 0x680000, 16 + 0x1000000)
SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def check_record(image: bytes, name: str, data: bytes, header: bytes,
                 status: int = 255) -> dict:
    entry = records(image).get(name)
    if (not entry or entry["status"] != status or
            entry["length"] != len(data) or
            image[16 + entry["data"]:16 + entry["header"]] != data or
            image[16 + entry["header"]:16 + entry["header"] + 4] != header[:4]):
        raise RuntimeError(f"{name}: missing or mismatched Archive record")
    expected_header = bytearray(header)
    expected_header[4] = status
    if image[16 + entry["header"]:16 + entry["header"] + 44] != expected_header:
        raise RuntimeError(f"{name}: header fields changed")
    return entry


def active_payloads(image: bytes) -> set[tuple[str, bytes]]:
    return {(name, image[16 + entry["data"]:16 + entry["header"]])
            for name, entry in records(image).items() if entry["status"] == 255}


def compact(output: Path, label: str, cli: Path, bundle: Path,
            flash: Path, state: Path) -> bytes:
    menu_state = output / f"{label}-menu.state"
    menu_screen = output / f"{label}-menu.png"
    menu = run(output / f"{label}-menu.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(state),
               "--keys", "yequ wait=300 2nd 0 " + "down " * 94 + "enter enter wait=300",
               "--max-cycles", "2400000000", "--save-state", str(menu_state),
               "--screenshot", str(menu_screen))
    if "resets: 0 " not in menu or screen_pixels(menu_screen) != GC_MENU_PIXELS:
        raise RuntimeError(f"{label}: GarbageCollect confirmation missing")
    before = flash.read_bytes()
    done_screen = output / f"{label}-done.png"
    done = run(output / f"{label}-done.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(menu_state),
               "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
               "--save-state", str(output / f"{label}-done.state"),
               "--screenshot", str(done_screen))
    after = flash.read_bytes()
    if ("resets: 0 " not in done or
            screen_pixels(done_screen) != GC_DONE_PIXELS or
            active_payloads(after) != active_payloads(before) or
            after[SIGNED] != before[SIGNED]):
        raise RuntimeError(f"{label}: GarbageCollect changed active payloads")
    return after


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed-flash", type=Path, default=SOURCE_FLASH)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-archive-replace-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(args.installed_flash, flash)
    project = output / "project"
    shutil.copytree(ROOT / "sdk/examples/archive_replace_project", project)
    built = build_project(project, linked=True)
    if built["libraries"] != ["archive_write"]:
        raise RuntimeError("replacement library was omitted")
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(project / "build/WRREPL.py"), "WRREPL",
        str(output / "sent.state"), "--archive")
    before = flash.read_bytes()
    home = boot(output, "home", cli, bundle, flash)
    staged = launch(output, "staged", cli, bundle, flash, home,
                    "down down down down enter wait=300")
    two_active = flash.read_bytes()
    old = check_record(two_active, "EVSAVA", OLD_DATA, OLD_HEADER)
    new = check_record(two_active, "EVSAVB", NEW_DATA, NEW_HEADER)
    if staged.getpixel((100, 100)) != (0, 255, 255) or \
            two_active[SIGNED] != before[SIGNED]:
        raise RuntimeError("two-active interrupted state failed")
    cold = boot(output, "staged-cold", cli, bundle, flash)
    staged_retry = launch(output, "staged-retry", cli, bundle, flash, cold,
                          "down down down down enter wait=300")
    if staged_retry.getpixel((100, 100)) != (0, 255, 255) or \
            flash.read_bytes()[ARCHIVE] != two_active[ARCHIVE]:
        raise RuntimeError("two-active state did not survive cold boot")
    compacted = compact(output, "two-active", cli, bundle, flash,
                        output / "staged-retry.state")
    moved_old = check_record(compacted, "EVSAVA", OLD_DATA, OLD_HEADER)
    moved_new = check_record(compacted, "EVSAVB", NEW_DATA, NEW_HEADER)
    after_gc_home = boot(output, "after-gc-home", cli, bundle, flash)
    after_gc = launch(output, "after-gc-open", cli, bundle, flash, after_gc_home,
                      "down down down down enter wait=300")
    if after_gc.getpixel((100, 100)) != (0, 255, 255):
        raise RuntimeError("App failed after two-active GarbageCollect")
    finished = launch(output, "finish", cli, bundle, flash,
                      output / "after-gc-open.state", "up wait=300")
    retired = flash.read_bytes()
    check_record(retired, "EVSAVA", OLD_DATA, OLD_HEADER, status=0)
    check_record(retired, "EVSAVB", NEW_DATA, NEW_HEADER)
    changes = {at for at in range(0x680000, 0x1000000)
               if compacted[16 + at] != retired[16 + at]}
    if finished.getpixel((100, 100)) != (0, 255, 0) or \
            changes != {moved_old["header"] + 4} or \
            retired[SIGNED] != compacted[SIGNED]:
        raise RuntimeError("replacement retirement changed unexpected flash bytes")
    final_home = boot(output, "final-home", cli, bundle, flash)
    final_open = launch(output, "final-open", cli, bundle, flash, final_home,
                        "down down down down enter wait=300")
    final_retry = launch(output, "final-retry", cli, bundle, flash,
                         output / "final-open.state", "up wait=300")
    if final_open.getpixel((100, 100)) != (0, 255, 255) or \
            final_retry.getpixel((100, 100)) != (0, 255, 0) or \
            flash.read_bytes()[ARCHIVE] != retired[ARCHIVE]:
        raise RuntimeError("completed replacement was not idempotent")
    compacted_final = compact(output, "retired", cli, bundle, flash,
                              output / "final-retry.state")
    final_new = check_record(compacted_final, "EVSAVB", NEW_DATA, NEW_HEADER)
    if "EVSAVA" in records(compacted_final):
        raise RuntimeError("retired record survived second GarbageCollect")
    directory = run(output / "directory.txt", str(sender), str(bundle), str(flash),
                    str(output / "directory.cbor"), "UNUSED",
                    str(output / "directory.state"), "--app-directory")
    if "EVSAVB type=15 archived=true" not in directory or \
            "EVSAVA type=15 archived=true" in directory:
        raise RuntimeError("OS directory has the wrong final save version")
    summary = {"old_header_before_gc": f"0x{old['header']:08x}",
               "new_header_before_gc": f"0x{new['header']:08x}",
               "old_header_after_gc": f"0x{moved_old['header']:08x}",
               "new_header_after_gc": f"0x{moved_new['header']:08x}",
               "new_header_after_second_gc": f"0x{final_new['header']:08x}",
               "two_active_state_survived_cold_boot_and_gc": True,
               "retirement_changed_only_old_status_byte": True,
               "completed_retry_idempotent": True,
               "final_directory_only_new_save": True,
               "signed_images_unchanged": True,
               "scope": "disposable emulator; experimental exact-content two-name replacement",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
