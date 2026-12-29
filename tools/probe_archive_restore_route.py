"""Trace the OS move of one archived Python script into RAM in the emulator."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from probe_launcher_capacity import read_ram
from probe_saved_registers import read_saved
from validate_archive_wrap import run


MOVE_KEYS = (
    "wait=2500 right right right down down enter wait=300 "
    "graph 5 enter wait=300 2nd toggle 2 " + "down " * 10 +
    "enter enter wait=300")
FILE_MANAGER_WITH_EVMOD_SHA256 = (
    "b6a59d7822a12a8c78603acd325e6eee054e840ceefc50bdccd048b169f4e700")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_flash", type=Path)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="archive-restore-route-",
                                   dir=ROOT / ".build"))
    source = args.source_flash.resolve().read_bytes()
    record = [item for item in entries(source)
              if item.name == "EVMOD" and item.status == 255]
    if len(record) != 1 or record[0].length != 43:
        raise RuntimeError("source needs the sole 43-byte archived EVMOD")
    header = record[0].header
    breakpoint_flash = output / "break.flash"
    breakpoint_flash.write_bytes(source)
    breakpoint_state = output / "break.state"
    stopped = run(output / "break.txt", str(cli), "run", str(bundle),
                  "--flash-file", str(breakpoint_flash), "--keys", MOVE_KEYS,
                  "--break", "0044ddf8", "--max-cycles", "2100000000",
                  "--save-state", str(breakpoint_state))
    if ("stop: breakpoint pc=0x0044ddf8" not in stopped or
            breakpoint_flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
            source[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("restore entry breakpoint changed")
    regs = read_saved(cli, bundle, breakpoint_flash, breakpoint_state)["registers"]
    if (regs["pc"] != "0x0044ddf8" or regs["r1"] != "0x00000000" or
            not 0x20000000 <= int(regs["r0"], 16) < 0x20200000):
        raise RuntimeError("restore entry registers changed")

    flash = output / "move.flash"
    flash.write_bytes(source)
    moved_state = output / "moved.state"
    report = run(output / "move.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--keys", MOVE_KEYS,
                 "--max-cycles", "2100000000", "--save-state", str(moved_state))
    moved = flash.read_bytes()
    changes = [at for at in range(0x380000, 0x1000000)
               if source[16 + at] != moved[16 + at]]
    if ("resets: 0 " not in report or changes != [header + 4] or
            moved[16 + header + 4] != 0):
        raise RuntimeError(f"restore changed unexpected flash bytes: {changes[:8]}")
    ram = read_ram(cli, bundle, flash, moved_state,
                   {"record": (0x20101c00, 48)})["record"]
    if (ram[20:25] != b"EVMOD" or b"VALUE = 42\r\n" not in ram):
        raise RuntimeError("RAM Python record did not appear")
    screen = output / "file-manager.png"
    home_report = run(output / "file-manager.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state",
                      str(moved_state), "--keys",
                      "on wait=4500 on wait=300 right right right down down "
                      "enter wait=300", "--max-cycles", "2600000000",
                      "--screenshot", str(screen))
    if ("resets: 0 " not in home_report or
            hashlib.sha256(screen.read_bytes()).hexdigest() !=
            FILE_MANAGER_WITH_EVMOD_SHA256):
        raise RuntimeError("File Manager did not list restored EVMOD")
    summary = {"restore_entry": regs["pc"],
               "entry_variable_list": regs["r0"],
               "entry_second_argument": regs["r1"],
               "retired_archive_status": f"0x{header + 4:08x}",
               "ram_record": "0x20101c00",
               "file_manager_lists_program": True,
               "signed_images_unchanged": True,
               "scope": "disposable emulator only; OS routine is not a stable API",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
