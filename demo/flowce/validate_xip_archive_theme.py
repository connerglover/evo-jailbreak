"""Verify native FlowEVO theme writes and fresh-boot Archive recovery."""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import shutil
import struct
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state
from demo.flowce.probe_main_session_archive import THEME_NAME, records
from demo.flowce.validate_xip_archive_session import SENDER, checked, guest

RAM_START, RAM_END = 0x200f0000, 0x20145000
COUNTERS = ("evo_archive_theme_load_calls", "evo_archive_theme_save_calls",
            "evo_archive_theme_save_failures", "evo_archive_theme_last_generation",
            "evo_theme_length", "evo_theme_bytes", "_ZL7theme_i",
            "evo_archive_last_generation")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("xip_scan_trial") and startup.get("owned_work_trial") and
            startup.get("xip_reloc_trial")):
        raise RuntimeError("requires an OS-owned XIP scanner guest run")
    data = int(startup["linked_data_base"], 16)
    actual_data = int(startup["actual_data_base"], 16)
    archived = int(startup["archive_address"], 16)
    image = (run / "attempt-0.bin").read_bytes()
    nm = subprocess.run(["arm-none-eabi-nm", str(run / "attempt-0.elf")],
                        cwd=ROOT, check=True, capture_output=True, text=True).stdout
    symbols = {}
    for name in COUNTERS:
        match = re.search(rf"^([0-9a-f]+) [A-Za-z] {re.escape(name)}$", nm, re.M)
        if not match:
            raise RuntimeError(f"missing native theme symbol {name}")
        symbols[name] = actual_data + int(match[1], 16) - data

    def inspect(label: str, flash: pathlib.Path, state: pathlib.Path,
                generation: int, theme: int, saves: int) -> dict:
        image_bytes = flash.read_bytes()[archived + 16:archived + 16 + len(image)]
        if image_bytes != image:
            raise RuntimeError(f"theme Archive write changed executable image at {label}")
        ram = dump_state(state, flash, RAM_START, RAM_END,
                         run / f"theme-{label}-ram.bin")

        def word(name: str) -> int:
            return struct.unpack_from("<I", ram, symbols[name] - RAM_START)[0]

        found = records(flash.read_bytes(), THEME_NAME, 1)
        latest = max(found, key=lambda row: row["generation"])
        theme_bytes = ram[symbols["evo_theme_bytes"] - RAM_START:
                          symbols["evo_theme_bytes"] - RAM_START + 2]
        result = {"theme_index": word("_ZL7theme_i"),
                  "theme_bytes": list(theme_bytes),
                  "load_calls": word("evo_archive_theme_load_calls"),
                  "save_calls": word("evo_archive_theme_save_calls"),
                  "save_failures": word("evo_archive_theme_save_failures"),
                  "loaded_generation": word("evo_archive_theme_last_generation"),
                  "session_generation": word("evo_archive_last_generation"),
                  "slots": [{"slot": row["slot"], "generation": row["generation"]}
                            for row in found]}
        if (result["theme_index"] != theme or
                theme_bytes != bytes((ord("0") + theme, 0)) or
                word("evo_theme_length") != 2 or
                result["loaded_generation"] != generation or
                result["save_calls"] != saves or
                result["save_failures"] != 0 or
                latest["generation"] != generation or
                latest["bytes"] != theme_bytes or
                result["session_generation"] != 3):
            raise RuntimeError(f"native theme state mismatch at {label}: {result}")
        return result

    flash = run / "theme-verify.flash"
    shutil.copyfile(run / "main-direct-third.flash", flash)
    first = guest(run, "theme-first", flash, run / "main-direct-third.state",
                  "graph wait=300 down down enter wait=300 2 wait=300", 700_000_000)
    first_result = inspect("first", flash, first, 1, 1, 1)
    second = guest(run, "theme-second", flash, first,
                   "graph wait=300 enter wait=300 3 wait=300", 700_000_000)
    second_result = inspect("second", flash, second, 2, 2, 2)
    saved = records(flash.read_bytes(), THEME_NAME, 1)
    if sorted(row["generation"] for row in saved) != [1, 2]:
        raise RuntimeError("two theme generations were not retained")

    def boot(label: str, source: pathlib.Path, generation: int, theme: int) -> dict:
        fresh_flash = run / f"theme-{label}.flash"
        shutil.copyfile(source, fresh_flash)
        sent = run / f"theme-{label}-sent.state"
        checked([str(SENDER), str(BUNDLE), str(fresh_flash), str(run / "XIPSCAN.py"),
                 "XIPSCAN", str(sent)], run / f"theme-{label}-send.log")
        installed = guest(run, f"theme-{label}-installed", fresh_flash, sent,
                          "on wait=300 right right right down down enter wait=300 enter wait=500",
                          800_000_000)
        launched = guest(run, f"theme-{label}-smartpad", fresh_flash, installed,
                         "on wait=300 enter wait=300 down down down right right enter wait=500",
                         900_000_000)
        result = inspect(label, fresh_flash, launched, generation, theme, 0)
        if result["load_calls"] != 1:
            raise RuntimeError(f"theme was not read once after {label} boot")
        return result

    fresh = boot("fresh", flash, 2, 2)
    damaged = bytearray(flash.read_bytes())
    latest = max(saved, key=lambda row: row["generation"])
    damaged[latest["data_offset"]] ^= 1
    corrupt = run / "theme-corrupt-source.flash"
    corrupt.write_bytes(damaged)
    if [row["generation"] for row in records(damaged, THEME_NAME, 1)] != [1]:
        raise RuntimeError("corruption did not leave the first theme record")
    fallback = boot("fallback", corrupt, 1, 1)

    quit_cmd = [sys.executable, str(ROOT / "demo/flowce/probe_main_quit.py"),
                str(run), "--start-flash", str(flash), "--start-state", str(second)]
    checked(quit_cmd, run / "theme-quit.log")
    quit_report = json.loads((run / "quit-summary.json").read_text())
    lifecycle = quit_report.get("os_allocator_lifecycle")
    if (not quit_report["reopen_screen_matches"] or not lifecycle or
            not lifecycle["firmware_release_traced"] or
            lifecycle["before"] != lifecycle["after_quit"] or
            sorted(row["generation"] for row in records(
                (run / "quit-home.flash").read_bytes(), THEME_NAME, 1)) != [1, 2]):
        raise RuntimeError("Quit did not release OS RAM or preserve themes")
    report = {"diagnostic_only": True, "os_version": "7.1.0.4421",
              "image_bytes": len(image),
              "os_allocation_bytes": json.loads((run / "pic-owned-verify.json").read_text())[
                  "os_allocation_bytes"],
              "first_write": first_result, "second_write": second_result,
              "fresh_boot": fresh, "corrupt_latest_fallback": fallback,
              "quit_released_os_ram_and_restored_smartpad": True,
              "hardware_ready": False}
    (run / "theme-archive-summary.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
