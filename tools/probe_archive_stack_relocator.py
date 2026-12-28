"""Test a RAM-copied Archive entry that locates its current flash record.

Host edits only disposable emulator flash. The relocated case appends a clone
below a retired hook; it is not guest GarbageCollect or a working App rebasing
scheme. Breakpoints prove the stack stub reaches the moved record's entry.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import tempfile

from audit_launcher_registry import ROOT, audit
from build import compile_payload
from trace_boot_validation import read_registers
from validate_archive_wrap import HOME_SHA256, run


OLD_DATA = 0x00FC376C
OLD_HEADER = OLD_DATA + 512
NEW_HEADER = 0x00FC3740
NEW_DATA = NEW_HEADER - 512
RAM_ENTRY = 0x2009ABB8


def patched_record(source: bytes, code: bytes) -> bytes:
    record = bytearray(source[16 + OLD_DATA:16 + OLD_DATA + 556])
    if (len(record) != 556 or record[512:516] != b"2TE#" or
            struct.unpack_from("<I", record, 528)[0] != 512 or
            len(code) > 72):
        raise RuntimeError("corrected SmartPad boot record or RAM stub changed")
    record[32:32 + len(code)] = code
    struct.pack_into("<I", record, 104, RAM_ENTRY | 1)
    return bytes(record)


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    source_path = ROOT / ".build/smartpad-reinstall-9lnbizzd/working.flash"
    audit(bundle)
    source = source_path.read_bytes()
    code, disassembly = compile_payload(
        ROOT / "payload/archive_stack_relocator.S",
        ROOT / ".build/archive-stack-relocator-build")
    output = Path(tempfile.mkdtemp(prefix="archive-stack-relocator-", dir=ROOT / ".build"))
    (output / "stub-disassembly.txt").write_text(disassembly, encoding="utf-8")
    record = patched_record(source, code)
    current = bytearray(source)
    current[16 + OLD_DATA:16 + OLD_DATA + 556] = record
    current_flash = output / "current.flash"
    current_flash.write_bytes(current)
    current_state = output / "current.state"
    current_report = run(output / "current.txt", str(cli), "run", str(bundle),
                         "--flash-file", str(current_flash),
                         "--break", f"{OLD_DATA + 112:08x}",
                         "--max-cycles", "700000000", "--save-state",
                         str(current_state))
    if (f"stop: breakpoint pc=0x{OLD_DATA + 112:08x}" not in current_report or
            "resets: 0 " not in current_report):
        raise RuntimeError("RAM stub did not locate the original hook")
    if current[16 + NEW_DATA:16 + OLD_DATA] != b"\xff" * 556:
        raise RuntimeError("append target is not erased")
    moved = bytearray(source)
    moved[16 + NEW_DATA:16 + OLD_DATA] = record
    moved[16 + OLD_HEADER + 4] = 0
    moved_flash = output / "moved.flash"
    moved_flash.write_bytes(moved)
    moved_state = output / "moved.state"
    moved_report = run(output / "moved.txt", str(cli), "run", str(bundle),
                       "--flash-file", str(moved_flash),
                       "--break", f"{NEW_DATA + 112:08x}",
                       "--max-cycles", "700000000", "--save-state",
                       str(moved_state))
    if (f"stop: breakpoint pc=0x{NEW_DATA + 112:08x}" not in moved_report or
            "resets: 0 " not in moved_report):
        raise RuntimeError("RAM stub did not locate the appended hook")
    registers = read_registers(cli, bundle, moved_flash, moved_state,
                               (0, 13, 14, 15))
    if registers[15] != NEW_DATA + 112:
        raise RuntimeError("moved hook breakpoint did not hold")
    home_screen = output / "home.png"
    continued = run(output / "home.txt", str(cli), "run", str(bundle),
                    "--flash-file", str(moved_flash), "--load-state",
                    str(moved_state), "--max-cycles", "700000000",
                    "--screenshot", str(home_screen))
    if ("resets: 0 " not in continued or
            hashlib.sha256(home_screen.read_bytes()).hexdigest() != HOME_SHA256 or
            moved_flash.read_bytes()[16 + 0x380000:16 + 0x680000] !=
            source[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("appended hook did not return to stock Home")
    summary = {"ram_stub_bytes": len(code),
               "original_entry": f"0x{OLD_DATA + 112:08x}",
               "appended_entry": f"0x{NEW_DATA + 112:08x}",
               "ram_stack_entry": f"0x{RAM_ENTRY:08x}",
               "both_entries_reached_without_guest_reset": True,
               "appended_case_returned_stock_home": True,
               "scope": "host-retired and appended Archive record on synthetic emulator flash; not guest GarbageCollect or full App relocation",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
