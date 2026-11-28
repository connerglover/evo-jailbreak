"""Check Archive save and fresh-boot restore for the OS-owned XIP scanner trial."""

from __future__ import annotations

import argparse
import hashlib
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
from demo.flowce.probe_main_session import parse_record
from demo.flowce.probe_main_session_archive import records
from demo.flowce.validate_xip_scanner import fnv32

SENDER = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
RAM_START, RAM_END = 0x200f0000, 0x20145000
NAMES = ("evo_archive_load_calls", "evo_archive_last_generation",
         "evo_archive_save_calls", "evo_archive_save_failures",
         "evo_session_length", "evo_session_bytes", "Last_Line", "Line")


def checked(command: list[str], log: pathlib.Path) -> str:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    output = result.stdout + result.stderr
    log.write_text(output, encoding="utf-8")
    if result.returncode or ("run" in command and "resets: 0 (" not in output):
        raise RuntimeError(f"guest command failed: {log}: {output[-900:]}")
    return output


def guest(run: pathlib.Path, label: str, flash: pathlib.Path,
          previous: pathlib.Path, keys: str, cycles: int) -> pathlib.Path:
    state = run / f"archive-xip-{label}.state"
    checked([str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
             "--load-state", str(previous), "--keys", keys,
             "--max-cycles", str(cycles), "--screenshot",
             str(run / f"archive-xip-{label}.png"), "--save-state", str(state)],
            run / f"archive-xip-{label}.log")
    if not state.is_file():
        raise RuntimeError(f"guest did not save {label} state")
    return state


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("xip_scan_trial") and startup.get("owned_work_trial") and
            startup.get("xip_reloc_trial")):
        raise RuntimeError("requires an OS-owned XIP scanner guest run")
    linked = int(startup["linked_address"], 16)
    archived = int(startup["archive_address"], 16)
    data = int(startup["linked_data_base"], 16)
    actual_data = int(startup["actual_data_base"], 16)
    image = (run / "attempt-0.bin").read_bytes()
    scanner = (run / "xip_scan_hook.c").read_text(encoding="ascii")
    if (f"0x{archived:08x}" in scanner or
            f"#define IMAGE_BYTES {len(image)}u" not in scanner or
            f"#define IMAGE_HASH 0x{fnv32(image):08x}u" not in scanner or
            not 0 < (run / "payload.bin").stat().st_size <= 4096):
        raise RuntimeError("guest installer contains a fixed address or wrong image identity")
    installed = dump_state(run / "install.state", run / "before-smartpad.flash",
                           0x2009c7ac, 0x2009c7b0,
                           run / "archive-xip-installed-pointer.bin")
    if int.from_bytes(installed, "little") != archived | 1:
        raise RuntimeError("guest scanner did not install the discovered Thumb pointer")
    symbols = {}
    nm = subprocess.run(["arm-none-eabi-nm", str(run / "attempt-0.elf")],
                        cwd=ROOT, check=True, capture_output=True, text=True).stdout
    for name in NAMES:
        match = re.search(rf"^([0-9a-f]+) [A-Za-z] {re.escape(name)}$", nm, re.M)
        if not match:
            raise RuntimeError(f"missing {name}")
        symbols[name] = actual_data + int(match[1], 16) - data

    def inspect(label: str, flash: pathlib.Path, state: pathlib.Path) -> tuple[dict, bytes]:
        raw_flash = flash.read_bytes()
        if raw_flash[archived + 16:archived + 16 + len(image)] != image:
            raise RuntimeError(f"Archive writes moved or changed XIP image at {label}")
        ram = dump_state(state, flash, RAM_START, RAM_END,
                         run / f"archive-xip-{label}-ram.bin")

        def word(address: int) -> int:
            return struct.unpack_from("<I", ram, address - RAM_START)[0]

        counters = {name: word(symbols[name]) for name in NAMES[:5]}
        count = word(symbols["Last_Line"])
        base = word(symbols["Line"])
        rows = []
        if count > 100 or not RAM_START <= base < RAM_END - 16 * count:
            raise RuntimeError(f"invalid guest history at {label}: {count}, {base:#x}")
        for index in range(count):
            pointer = word(base + 16 * index)
            if not RAM_START <= pointer < RAM_END - 64:
                raise RuntimeError(f"history pointer outside OS block at {label}")
            rows.append(ram[pointer - RAM_START:pointer - RAM_START + 64]
                        .split(b"\0", 1)[0].decode("latin1"))
        length = counters["evo_session_length"]
        session = ram[symbols["evo_session_bytes"] - RAM_START:
                      symbols["evo_session_bytes"] - RAM_START + length]
        return {"counters": counters, "rows": rows,
                "session_sha256": hashlib.sha256(session).hexdigest(),
                "valid_slots": [{"slot": item["slot"],
                                 "generation": item["generation"],
                                 "bytes": len(item["bytes"])}
                                for item in records(raw_flash)]}, session

    snapshots = {}
    for label in ("first", "second", "third"):
        snapshots[label], session = inspect(
            label, run / f"main-direct-{label}.flash",
            run / f"main-direct-{label}.state")
        expected_generation = ("first", "second", "third").index(label) + 1
        if (snapshots[label]["counters"]["evo_archive_last_generation"] !=
                expected_generation or
                snapshots[label]["counters"]["evo_archive_save_failures"] != 0):
            raise RuntimeError(f"Archive save failed at {label}: {snapshots[label]}")
    saved = records((run / "main-direct-third.flash").read_bytes())
    latest = max(saved, key=lambda item: item["generation"])
    history = [row["text"] for row in parse_record(latest["bytes"])["rows"]]
    if (len(saved) != 2 or latest["generation"] != 3 or
            latest["bytes"] != session or
            snapshots["third"]["rows"][:len(history)] != history or
            history != ["1+1", "2", "2+3", "5", "(2+3)*2"]):
        raise RuntimeError("third guest session does not match newest Archive record")

    def boot_saved(label: str, source: pathlib.Path,
                   expected: dict, expected_rows: list[str]) -> dict:
        flash = run / f"archive-xip-{label}.flash"
        shutil.copyfile(source, flash)
        sent = run / f"archive-xip-{label}-sent.state"
        checked([str(SENDER), str(BUNDLE), str(flash), str(run / "XIPSCAN.py"),
                 "XIPSCAN", str(sent)], run / f"archive-xip-{label}-send.log")
        installed = guest(run, f"{label}-installed", flash, sent,
                          "on wait=300 right right right down down enter wait=300 enter wait=500",
                          800_000_000)
        smartpad = guest(run, f"{label}-smartpad", flash, installed,
                         "on wait=300 enter wait=300 down down down right right enter wait=500",
                         900_000_000)
        fresh, restored = inspect(label, flash, smartpad)
        counters = fresh["counters"]
        if (counters["evo_archive_load_calls"] != 1 or
                counters["evo_archive_last_generation"] != expected["generation"] or
                counters["evo_archive_save_calls"] != 0 or
                counters["evo_archive_save_failures"] != 0 or
                restored != expected["bytes"] or fresh["rows"] != expected_rows):
            raise RuntimeError(f"fresh guest did not restore {label} session: {fresh}")
        return fresh

    fresh = boot_saved("fresh", run / "main-direct-third.flash", latest, history)
    quit_flash = run / "quit-home.flash"
    if not quit_flash.is_file():
        raise RuntimeError("run probe_main_quit.py with the matching third flash and state")
    quit_report = json.loads((run / "quit-summary.json").read_text())
    lifecycle = quit_report.get("os_allocator_lifecycle")
    if (not quit_report["reopen_screen_matches"] or
            not lifecycle or not lifecycle["firmware_release_traced"] or
            lifecycle["before"] != lifecycle["after_quit"]):
        raise RuntimeError("normal Quit did not release OS RAM and restore SmartPad")
    quit_records = records(quit_flash.read_bytes())
    after_quit = max(quit_records, key=lambda item: item["generation"])
    quit_history = [row["text"] for row in parse_record(after_quit["bytes"])["rows"]]
    if (after_quit["generation"] != 4 or
            quit_history != history + ["10", "kill"]):
        raise RuntimeError("normal Quit did not flush the final result")
    quit_fresh = boot_saved("quit-fresh", quit_flash, after_quit, quit_history)
    older = min(saved, key=lambda item: item["generation"])
    damaged = bytearray((run / "main-direct-third.flash").read_bytes())
    damaged[latest["data_offset"]] ^= 1
    corrupt_source = run / "archive-xip-corrupt-source.flash"
    corrupt_source.write_bytes(damaged)
    remaining = records(damaged)
    if len(remaining) != 1 or remaining[0]["generation"] != older["generation"]:
        raise RuntimeError("corruption did not leave the previous valid slot")
    older_history = [row["text"] for row in parse_record(older["bytes"])["rows"]]
    fallback = boot_saved("fallback", corrupt_source, older, older_history)
    report = {"diagnostic_only": True, "os_version": "7.1.0.4421",
              "guest_scanner_installed_pointer": f"0x{archived | 1:08x}",
              "xip_image_unchanged_after_saves": True,
              "firmware_release_and_smartpad_restore": True,
              "save_stages": snapshots, "fresh_boot": fresh,
              "quit_fresh_boot": quit_fresh,
              "corrupt_latest_fallback": fallback,
              "restored_history": history,
              "unsaved_latest_result": snapshots["third"]["rows"][len(history):],
              "hardware_ready": False}
    (run / "archive-xip-summary.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
