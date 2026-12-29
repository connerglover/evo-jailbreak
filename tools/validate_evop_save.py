"""Validate two-slot EVOP saved bytes through cold boots and guest GC."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import tempfile
import zlib

from archive_checkpoint_scan import entries, python_source
from archive_python_record import encode
from audit_launcher_registry import ROOT, audit
from evo_sdk import build as build_project
from probe_evop_relocated_runner import patch as patch_runner
from probe_evop_runner import boot, launch
from validate_archive_wrap import run
from validate_evop_archive_replace import compact


SOURCE_FLASH = ROOT / ".build/guest-resident-upgrade-lipt786_/working.flash"
ARCHIVE = slice(16 + 0x680000, 16 + 0x1000000)
SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def expected_record(name: str, sequence: int, value: bytes) -> tuple[bytes, bytes, bytes]:
    line = (f"#EVS1:{sequence:08x}:{len(value):02x}:"
            f"{zlib.crc32(value):08x}:{value.hex()}\n").encode("ascii")
    while (26 + len(name) + len(line) + 1) & 3:
        line += b" "
    data, header = encode(name, line)
    return data, header, line.replace(b"\n", b"\r\n")


def check(image: bytes, name: str, sequence: int, value: bytes,
          status: int = 255):
    matching = [entry for entry in entries(image) if entry.name == name]
    if not matching:
        raise RuntimeError(f"{name}: missing record")
    entry = matching[-1]
    data, header, source = expected_record(name, sequence, value)
    wanted_header = bytearray(header)
    wanted_header[4] = status
    if (entry.status != status or entry.length != len(data) or
            image[16 + entry.data:16 + entry.header] != data or
            image[16 + entry.header:16 + entry.header + 44] != wanted_header):
        raise RuntimeError(f"{name}: wrong saved-byte record")
    if status == 255 and python_source(image, entry) != source:
        raise RuntimeError(f"{name}: source decoder disagrees")
    return entry


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed-flash", type=Path,
                        help="use a compatible relocated-runner fixture")
    parser.add_argument("--exit-only", action="store_true",
                        help="stop after testing Y= from the two-active App screen")
    parser.add_argument("--exit-initial", action="store_true",
                        help="stop after testing Y= from the first saved value")
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-save-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    if args.installed_flash:
        shutil.copyfile(args.installed_flash, flash)
    else:
        patch_runner(SOURCE_FLASH, flash)
    project = output / "project"
    shutil.copytree(ROOT / "sdk/examples/archive_save_project", project)
    built = build_project(project, linked=True)
    if built["libraries"] != ["archive_save"]:
        raise RuntimeError("save library omitted from project")
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(project / "build/EVSTORE.py"), "EVSTORE",
        str(output / "sent.state"), "--archive")
    before = flash.read_bytes()
    (output / "before-first-run.flash").write_bytes(before)
    home = boot(output, "home", cli, bundle, flash)
    initial = launch(output, "initial", cli, bundle, flash, home,
                     "down down down down enter wait=300")
    first = flash.read_bytes()
    (output / "after-first-run.flash").write_bytes(first)
    old = check(first, "SAVETSTA", 1, b"\x11")
    if initial.getpixel((100, 100)) != (0, 0, 255) or first[SIGNED] != before[SIGNED]:
        raise RuntimeError("first saved-byte write failed")
    if args.exit_initial:
        exit_flash = output / "exit.flash"
        shutil.copyfile(flash, exit_flash)
        exited = launch(output, "exit-initial", cli, bundle, exit_flash,
                        output / "initial.state", "yequ wait=300")
        print(json.dumps({"exit_screen_rgb": exited.getpixel((100, 100)),
                          "evidence_dir": str(output)}, indent=2))
        return
    cold = boot(output, "first-cold", cli, bundle, flash)
    reopened = launch(output, "first-reopen", cli, bundle, flash, cold,
                      "down down down down enter wait=300")
    if reopened.getpixel((100, 100)) != (0, 0, 255) or \
            flash.read_bytes()[ARCHIVE] != first[ARCHIVE]:
        raise RuntimeError("first saved value did not survive cold boot")

    # Host-stage a complete next record without retiring the old one. This
    # models the transaction boundary, not an actual interrupted flash call.
    staged = bytearray(flash.read_bytes())
    chain = entries(staged)
    free = chain[-1].data - 44
    data2, header2, _ = expected_record("SAVETSTB", 2, b"\x22")
    start2 = free - len(data2)
    if staged[16 + start2:16 + free + 44] != b"\xff" * (len(data2) + 44):
        raise RuntimeError("second save target is not erased")
    staged[16 + start2:16 + free] = data2
    staged[16 + free:16 + free + 44] = header2
    flash.write_bytes(staged)
    check(staged, "SAVETSTA", 1, b"\x11")
    check(staged, "SAVETSTB", 2, b"\x22")
    staged_home = boot(output, "staged-home", cli, bundle, flash)
    staged_open = launch(output, "staged-open", cli, bundle, flash, staged_home,
                         "down down down down enter wait=300")
    if staged_open.getpixel((100, 100)) != (0, 255, 0) or \
            flash.read_bytes()[ARCHIVE] != staged[ARCHIVE]:
        raise RuntimeError("reader did not choose the newer interrupted save")
    if args.exit_only:
        exit_flash = output / "exit.flash"
        shutil.copyfile(flash, exit_flash)
        exited = launch(output, "exit-only", cli, bundle, exit_flash,
                        output / "staged-open.state", "yequ wait=300")
        print(json.dumps({"exit_screen_rgb": exited.getpixel((100, 100)),
                          "evidence_dir": str(output)}, indent=2))
        return
    two_active_gc = compact(output, "two-active", cli, bundle, flash,
                            output / "staged-open.state")
    moved_old = check(two_active_gc, "SAVETSTA", 1, b"\x11")
    check(two_active_gc, "SAVETSTB", 2, b"\x22")
    gc_home = boot(output, "gc-home", cli, bundle, flash)
    gc_open = launch(output, "gc-open", cli, bundle, flash, gc_home,
                     "down down down down enter wait=300")
    if gc_open.getpixel((100, 100)) != (0, 255, 0):
        raise RuntimeError("newer value was lost after GC")
    settled = launch(output, "settled", cli, bundle, flash,
                     output / "gc-open.state", "up wait=300")
    after_settle = flash.read_bytes()
    check(after_settle, "SAVETSTA", 1, b"\x11", status=0)
    check(after_settle, "SAVETSTB", 2, b"\x22")
    changed = {at for at in range(0x680000, 0x1000000)
               if two_active_gc[16 + at] != after_settle[16 + at]}
    if settled.getpixel((100, 100)) != (0, 255, 0) or \
            changed != {moved_old.header + 4}:
        raise RuntimeError("interrupted save settlement wrote unexpected bytes")
    third = launch(output, "third", cli, bundle, flash,
                   output / "settled.state", "down wait=300")
    after_third = flash.read_bytes()
    check(after_third, "SAVETSTA", 3, b"\x33")
    check(after_third, "SAVETSTB", 2, b"\x22", status=0)
    if third.getpixel((100, 100)) != (255, 255, 0) or \
            after_third[SIGNED] != before[SIGNED]:
        raise RuntimeError("later guest save update failed")
    final_gc = compact(output, "final", cli, bundle, flash,
                       output / "third.state")
    final_record = check(final_gc, "SAVETSTA", 3, b"\x33")
    if any(entry.name == "SAVETSTB" for entry in entries(final_gc)):
        raise RuntimeError("retired second slot survived final GC")
    final_home = boot(output, "final-home", cli, bundle, flash)
    final_open = launch(output, "final-open", cli, bundle, flash, final_home,
                        "down down down down enter wait=300")
    if final_open.getpixel((100, 100)) != (255, 255, 0) or \
            flash.read_bytes()[ARCHIVE] != final_gc[ARCHIVE]:
        raise RuntimeError("latest save did not survive final cold boot")
    directory = run(output / "directory.txt", str(sender), str(bundle), str(flash),
                    str(output / "directory.cbor"), "UNUSED",
                    str(output / "directory.state"), "--app-directory")
    if "SAVETSTA type=15 archived=true" not in directory or \
            "SAVETSTB type=15 archived=true" in directory:
        raise RuntimeError("OS directory did not show only the current save")
    summary = {"initial_header": f"0x{old.header:08x}",
               "moved_old_header": f"0x{moved_old.header:08x}",
               "final_header": f"0x{final_record.header:08x}",
               "interrupted_read_chose_sequence_2": True,
               "settlement_changed_only_old_status": True,
               "guest_update_sequence_3": True,
               "two_garbage_collections_preserved_latest": True,
               "final_cold_boot_and_directory": True,
               "signed_images_unchanged": True,
               "scope": "disposable emulator; one-byte example of bounded two-slot save API",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
