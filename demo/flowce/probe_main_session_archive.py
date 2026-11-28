"""Verify FlowEVO's live Archive save and fresh-boot restore in the emulator.

Run after EVO_MAIN_ARCHIVE_FILE_TRIAL=1 probe_phase3_guest.py --main-direct.
The linked image uses unowned trial RAM and must not be sent to hardware.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import zlib

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state
from demo.flowce.probe_main_session import parse_record

SENDER = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
NAME = bytes.fromhex("05e804e812e804e812e812e8")
THEME_NAME = bytes.fromhex("05e804e812e804e813e813e8")
RAM_START, RAM_END = 0x20090000, 0x20110000


def records(flash: bytes, name_tokens: bytes = NAME,
            minimum_length: int = 8) -> list[dict]:
    found = []
    magic = bytes.fromhex("32544523")
    at = 0
    while (at := flash.find(magic, at)) >= 0:
        p = at
        at += 1
        if p + 44 > len(flash) or p & 3 or flash[p + 28:p + 40] != name_tokens:
            continue
        status, _, kind, total, prefix, name_bytes = struct.unpack_from("<6I", flash, p + 4)
        slot = flash[p + 40:p + 42]
        if (status, kind, prefix, name_bytes) != (255, 19, 8, 14) or slot not in (
                b"\x01\xe4", b"\x02\xe4"):
            continue
        index = slot[0] - 1
        body = p - ((total + 3) & ~3)
        if body < 0 or total < 85 or flash[body:body + 8] != bytes.fromhex(
                "0100000001130000"):
            continue
        marker = flash.find(b"FEVS", body + 8, min(body + 128, p))
        if marker < 0 or marker + 24 > p:
            continue
        version, generation, length, crc, record_slot = struct.unpack_from(
            "<5I", flash, marker + 4)
        data = flash[marker + 24:marker + 24 + length]
        if (version != 2 or not generation or record_slot != index or
                length < minimum_length or length > 24576 or len(data) != length or
                zlib.crc32(data) != crc or marker + 24 + length + 1 != body + total):
            continue
        found.append({"slot": index, "generation": generation, "bytes": data,
                      "metadata_offset": p, "data_offset": marker + 24})
    return found


def checked(command: list[str], log: pathlib.Path | None = None) -> str:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    output = result.stdout + result.stderr
    if log:
        log.write_text(output, encoding="utf-8")
    if result.returncode:
        raise RuntimeError(f"command failed ({result.returncode}): {command[:3]}\n{output[-900:]}")
    return output


def run_guest(run: pathlib.Path, label: str, flash: pathlib.Path,
              previous: pathlib.Path, keys: str, cycles: int) -> pathlib.Path:
    state = run / f"archive-{label}.state"
    output = checked([str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
                      "--load-state", str(previous), "--keys", keys,
                      "--max-cycles", str(cycles), "--screenshot",
                      str(run / f"archive-{label}.png"), "--save-state", str(state)],
                     run / f"archive-{label}.log")
    if "resets: 0 (" not in output or not state.is_file():
        raise RuntimeError(f"guest failed during {label}")
    return state


def elf_symbols(elf: pathlib.Path) -> dict[str, int]:
    output = checked(["arm-none-eabi-nm", str(elf)])
    names = ("evo_archive_load_calls", "evo_archive_last_generation",
             "evo_archive_save_calls", "evo_archive_save_failures",
             "evo_session_length", "evo_session_bytes", "Last_Line", "Line")
    result = {}
    for name in names:
        match = re.search(rf"^([0-9a-f]+) [A-Za-z] {re.escape(name)}$", output, re.M)
        if not match:
            raise RuntimeError(f"missing linked symbol: {name}")
        result[name] = int(match[1], 16)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.evidence_dir.resolve()
    flashes = list(run.glob("attempt-1-pad-*.flash"))
    if len(flashes) != 1:
        raise RuntimeError(f"expected one selected source flash; found {len(flashes)}")
    if not all(path.is_file() for path in (run / "XIPLONG.py", run / "attempt-1.elf")):
        raise RuntimeError("missing linked image or guest-facing launcher")
    source = flashes[0]
    source_bytes = source.read_bytes()
    image = (run / "attempt-1.bin").read_bytes()
    startup = json.loads((run / "startup-summary.json").read_text(encoding="utf-8"))
    address = int(startup["linked_address"], 16)
    if source_bytes[address + 16:address + 16 + len(image)] != image:
        raise RuntimeError("Archive writes changed the address-fixed executable image")
    saved = records(source_bytes)
    if len(saved) != 2 or {record["slot"] for record in saved} != {0, 1}:
        raise RuntimeError("expected two valid Archive session slots after upstream replay")
    latest = max(saved, key=lambda record: record["generation"])
    decoded = parse_record(latest["bytes"])
    history = [row["text"] for row in decoded["rows"]]
    if history[:6] != ["1+1", "2", "2+3", "5", "(2+3)*2", "10"]:
        raise RuntimeError(f"upstream saved history mismatch: {history}")

    flash = run / "archive-fresh.flash"
    shutil.copyfile(source, flash)
    sent = run / "archive-fresh-sent.state"
    checked([str(SENDER), str(BUNDLE), str(flash), str(run / "XIPLONG.py"),
             "XIPLONG", str(sent)], run / "archive-fresh-send.log")
    installed = run_guest(run, "installed", flash, sent,
                          "on wait=300 right right right down down enter wait=300 enter wait=500",
                          800_000_000)
    smartpad = run_guest(run, "smartpad", flash, installed,
                         "on wait=300 enter wait=300 down down down right right enter wait=500",
                         900_000_000)

    symbols = elf_symbols(run / "attempt-1.elf")
    ram = dump_state(smartpad, flash, RAM_START, RAM_END, run / "archive-fresh-ram.bin")

    def word(address: int) -> int:
        if not RAM_START <= address <= RAM_END - 4:
            raise RuntimeError(f"pointer outside diagnostic RAM: 0x{address:08x}")
        return struct.unpack_from("<I", ram, address - RAM_START)[0]

    def symbol_word(name: str) -> int:
        return word(symbols[name])

    counts = {name: symbol_word(name) for name in (
        "evo_archive_load_calls", "evo_archive_last_generation",
        "evo_archive_save_calls", "evo_archive_save_failures", "evo_session_length")}
    if counts != {"evo_archive_load_calls": 1,
                  "evo_archive_last_generation": latest["generation"],
                  "evo_archive_save_calls": 0, "evo_archive_save_failures": 0,
                  "evo_session_length": len(latest["bytes"])}:
        raise RuntimeError(f"fresh-boot Archive adapter counters mismatch: {counts}")
    start = symbols["evo_session_bytes"] - RAM_START
    if ram[start:start + len(latest["bytes"])] != latest["bytes"]:
        raise RuntimeError("fresh-boot guest RAM session differs from saved Archive record")
    count, base = symbol_word("Last_Line"), symbol_word("Line")
    if count != len(history):
        raise RuntimeError(f"restored history row count differs: {count} != {len(history)}")
    restored = []
    for index in range(count):
        pointer = word(base + 16 * index)
        offset = pointer - RAM_START
        if not 0 <= offset < len(ram) - 64:
            raise RuntimeError(f"history row {index} points outside diagnostic RAM")
        restored.append(ram[offset:offset + 64].split(b"\0", 1)[0].decode("latin1"))
    if restored != history:
        raise RuntimeError(f"fresh-boot guest history differs: {restored} != {history}")
    if word(0x200a75e0) != 0x2009c7a0 or word(0x2009c7b8) != 0x4d41494e:
        raise RuntimeError("fresh-boot SmartPad hook/lifecycle did not survive")

    checked([sys.executable, str(ROOT / "demo/flowce/probe_main_quit.py"), str(run),
             "--start-flash", str(flash), "--start-state", str(smartpad)],
            run / "archive-fresh-quit.log")
    quit_report = json.loads((run / "quit-summary.json").read_text(encoding="utf-8"))
    if not (quit_report["upstream_quit_to_original_smartpad"] and
            quit_report["reopen_screen_matches"]):
        raise RuntimeError("fresh-boot Quit/reopen validation failed")

    # Damage only a copy of the newest slot. A fresh guest should select the
    # prior CRC-valid slot, exercising actual native fallback after reboot.
    older = min(saved, key=lambda record: record["generation"])
    corrupt = run / "archive-corrupt-latest.flash"
    damaged = bytearray(source_bytes)
    damaged[latest["data_offset"]] ^= 1
    corrupt.write_bytes(damaged)
    remaining = records(damaged)
    if len(remaining) != 1 or remaining[0]["generation"] != older["generation"]:
        raise RuntimeError("corruption setup did not leave exactly one valid older slot")
    corrupt_sent = run / "archive-corrupt-sent.state"
    checked([str(SENDER), str(BUNDLE), str(corrupt), str(run / "XIPLONG.py"),
             "XIPLONG", str(corrupt_sent)], run / "archive-corrupt-send.log")
    corrupt_installed = run_guest(
        run, "corrupt-installed", corrupt, corrupt_sent,
        "on wait=300 right right right down down enter wait=300 enter wait=500",
        800_000_000)
    corrupt_smartpad = run_guest(
        run, "corrupt-smartpad", corrupt, corrupt_installed,
        "on wait=300 enter wait=300 down down down right right enter wait=500",
        900_000_000)
    fallback_ram = dump_state(corrupt_smartpad, corrupt, RAM_START, RAM_END,
                              run / "archive-corrupt-ram.bin")

    def fallback_word(name: str) -> int:
        return struct.unpack_from("<I", fallback_ram, symbols[name] - RAM_START)[0]

    if (fallback_word("evo_archive_load_calls") != 1 or
            fallback_word("evo_archive_last_generation") != older["generation"] or
            fallback_word("evo_archive_save_calls") != 0 or
            fallback_word("evo_session_length") != len(older["bytes"]) or
            fallback_ram[start:start + len(older["bytes"])] != older["bytes"]):
        raise RuntimeError("fresh guest did not recover the previous valid Archive slot")
    fallback_history = [row["text"] for row in parse_record(older["bytes"])["rows"]]
    fallback_count = fallback_word("Last_Line")
    if fallback_count != len(fallback_history):
        raise RuntimeError("fallback session did not restore its history row count")
    fallback_base = fallback_word("Line")
    fallback_rows = []
    for index in range(fallback_count):
        pointer = struct.unpack_from("<I", fallback_ram,
                                     fallback_base + 16 * index - RAM_START)[0]
        offset = pointer - RAM_START
        if not 0 <= offset < len(fallback_ram) - 64:
            raise RuntimeError("fallback history row points outside diagnostic RAM")
        fallback_rows.append(fallback_ram[offset:offset + 64].split(b"\0", 1)[0]
                             .decode("latin1"))
    if fallback_rows != fallback_history:
        raise RuntimeError("corrupt-slot fallback did not restore the older history")

    report = {"diagnostic_only": True, "os_version": "7.1.0.4421",
              "archive_slots": [{"slot": record["slot"],
                                 "generation": record["generation"],
                                 "session_bytes": len(record["bytes"])}
                                for record in sorted(saved, key=lambda record: record["slot"])],
              "latest_generation": latest["generation"],
              "fresh_boot_load_calls": counts["evo_archive_load_calls"],
              "fresh_boot_save_calls": counts["evo_archive_save_calls"],
              "fresh_boot_history": restored, "quit_and_reopen_original_smartpad": True,
              "corrupt_latest_fallback_generation": older["generation"],
              "corrupt_latest_fallback_history": fallback_rows,
              "aircr_resets": 0, "hardware_ready": False, "evidence_dir": str(run)}
    (run / "archive-fresh-summary.json").write_text(json.dumps(report, indent=2) + "\n",
                                                    encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
