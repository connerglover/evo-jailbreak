"""Measure the OS handle arena from a saved Home state in the emulator.

This is an emulator GDB intervention, not a guest-delivered loader or hardware
ABI. It never runs against an original flash file: every request gets a copy.
Run after EVO_MAIN_ARCHIVE_FILE_TRIAL=1 main-direct probe.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state

HOME_PC = 0x00160B8C  # checked against the saved OS 7.1.0.4421 Home state
ALLOC = 0x00451020  # firmware wrapper; r0=kind, r1=byte count, r0=handle or 0
DESCRIPTOR = 0x2009B214
HANDLE = 0x2017D124  # expected in this exact Home state; used only for inspection
MARKER = 0x42C0FFEE
RAM_START, RAM_END = 0x20100000, 0x20180000


def digest(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def symbol(elf: pathlib.Path, name: str) -> int:
    result = subprocess.run(["arm-none-eabi-nm", str(elf)], cwd=ROOT,
                            capture_output=True, text=True, check=True)
    match = re.search(rf"^([0-9a-f]+) [A-Za-z] {re.escape(name)}$",
                      result.stdout, re.M)
    if not match:
        raise RuntimeError(f"missing linked symbol {name}")
    return int(match[1], 16)


def request(run: pathlib.Path, source_flash: pathlib.Path,
            size: int, mark_payload: bool = False) -> dict:
    trial_flash = run / f"os-arena-{size}.flash"
    shutil.copyfile(source_flash, trial_flash)
    command = [str(CLI), "run", str(BUNDLE), "--flash-file", str(trial_flash),
               "--load-state", str(run / "home.state"), "--gdb", "0"]
    if mark_payload:
        command += ["--save-state", str(run / "os-arena-marked.state")]
    process = subprocess.Popen(
        command,
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert process.stderr is not None
        line = process.stderr.readline()
        port = re.search(r"127\.0\.0\.1:(\d+)", line)
        if not port:
            raise RuntimeError(f"GDB server rejected Home state: {line.strip()}")
        commands = [
            f"target remote 127.0.0.1:{port[1]}",
            "info registers pc sp lr",
            "set $r0=1",
            f"set $r1={size}",
            f"set $lr=0x{HOME_PC | 1:08x}",
            f"tbreak *0x{HOME_PC:08x}",
            f"set $pc=0x{ALLOC:08x}",
            "continue",
            "info registers pc r0 sp",
            f"x/16wx 0x{DESCRIPTOR:08x}",
            f"x/2wx 0x{HANDLE:08x}",
        ]
        if mark_payload:
            commands += ["set $data=*(unsigned int*)$r0",
                         f"set {{unsigned int}}$data=0x{MARKER:08x}",
                         "x/1wx $data"]
        commands.append("detach")
        command = ["arm-none-eabi-gdb", "-q", "-batch"]
        for instruction in commands:
            command += ["-ex", instruction]
        result = subprocess.run(command, cwd=ROOT, capture_output=True,
                                text=True, timeout=20)
        transcript = result.stdout + result.stderr
        (run / f"os-arena-{size}.gdb.txt").write_text(transcript, encoding="utf-8")
        if result.returncode or "Temporary breakpoint 1," not in transcript:
            raise RuntimeError(f"allocator call did not return: {transcript[-900:]}")
        starts = re.findall(r"(?:^|\n)0x([0-9a-f]+) in \?\? \(\)", result.stdout)
        if not starts or int(starts[0], 16) != HOME_PC:
            raise RuntimeError(f"unexpected initial PC: {starts[:1]}")
        register_lines = re.findall(r"^r0\s+0x([0-9a-f]+)", result.stdout, re.M)
        if len(register_lines) != 1:
            raise RuntimeError("no unique allocator return register")
        value = int(register_lines[0], 16)
        initial = re.findall(r"^0x2009b224:\s+([^\n]+)", result.stdout, re.M)
        if len(initial) != 1:
            raise RuntimeError("no allocator descriptor read")
        # +0x14 is the current data boundary, +0x1c the fixed arena end.
        words = [int(item, 16) for item in re.findall(r"0x([0-9a-f]+)", initial[0])]
        if len(words) != 4:
            raise RuntimeError("malformed allocator descriptor")
        handle_line = re.findall(r"^0x2017d124:\s+([^\n]+)", result.stdout, re.M)
        if len(handle_line) != 1:
            raise RuntimeError("no handle read")
        handle_word = int(re.search(r"0x([0-9a-f]+)", handle_line[0])[1], 16)
        return {"request_bytes": size, "handle": f"0x{value:08x}",
                "succeeded": value != 0,
                "data_boundary_after": f"0x{words[1]:08x}",
                "arena_end": f"0x{words[3]:08x}",
                "handle_first_word": f"0x{handle_word:08x}"}
    finally:
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def run_guest(run: pathlib.Path, label: str, source_flash: pathlib.Path,
              source_state: pathlib.Path, keys: str, cycles: int,
              break_at: int | None = None) -> tuple[pathlib.Path, pathlib.Path]:
    flash = run / f"os-arena-{label}.flash"
    state = run / f"os-arena-{label}.state"
    shutil.copyfile(source_flash, flash)
    command = [str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
               "--load-state", str(source_state), "--keys", keys,
               "--max-cycles", str(cycles), "--save-state", str(state)]
    if break_at is not None:
        command += ["--break", f"0x{break_at:08x}"]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    output = result.stdout + result.stderr
    (run / f"os-arena-{label}.log").write_text(output, encoding="utf-8")
    stop = "stop: breakpoint" if break_at is not None else "stop: cycle-limit"
    if result.returncode or stop not in output or "resets: 0 (" not in output:
        raise RuntimeError(f"guest failed during {label}: {output[-900:]}")
    return state, flash


def snapshot(run: pathlib.Path, label: str, state: pathlib.Path,
             flash: pathlib.Path) -> dict:
    ram = dump_state(state, flash, RAM_START, RAM_END,
                     run / f"os-arena-{label}-ram.bin")

    def word(address: int) -> int:
        if not RAM_START <= address <= RAM_END - 4:
            raise RuntimeError(f"pointer outside guest RAM: 0x{address:08x}")
        return int.from_bytes(ram[address - RAM_START:address - RAM_START + 4], "little")

    data = word(HANDLE)
    return {"handle": f"0x{HANDLE:08x}", "data_pointer": f"0x{data:08x}",
            "value_at_data_pointer": f"0x{word(data):08x}",
            "value_at_initial_address": f"0x{word(0x20121AEC):08x}"}


def lifetime(run: pathlib.Path, app_entry: int) -> dict:
    marked_state = run / "os-arena-marked.state"
    marked_flash = run / "os-arena-64.flash"
    marked = snapshot(run, "marked", marked_state, marked_flash)
    home_state, home_flash = run_guest(run, "home-nav", marked_flash,
                                      marked_state, "right left wait=600",
                                      1_700_000_000)
    home = snapshot(run, "home-nav", home_state, home_flash)
    entry_state, entry_flash = run_guest(
        run, "at-main", home_flash, home_state,
        "down down down right right enter wait=300", 450_000_000,
        break_at=app_entry)
    entry = snapshot(run, "at-main", entry_state, entry_flash)
    after_state, after_flash = run_guest(run, "after-main", entry_flash,
                                        entry_state, "wait=300", 300_000_000)
    after = snapshot(run, "after-main", after_state, after_flash)
    if not (marked["data_pointer"] == home["data_pointer"] == "0x20121aec" and
            entry["data_pointer"] == after["data_pointer"] == "0x20102aec" and
            all(item["value_at_data_pointer"] == f"0x{MARKER:08x}"
                for item in (marked, home, entry)) and
            after["value_at_data_pointer"] == "0x00000000" and
            after["value_at_initial_address"] == f"0x{MARKER:08x}"):
        raise RuntimeError(f"unexpected relocation/overlap result: {marked, home, entry, after}")
    return {"marked": marked, "after_home_navigation": home,
            "at_native_entry": entry, "after_native_initialization": after,
            "native_entry": f"0x{app_entry:08x}", "aircr_resets": 0}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.evidence_dir.resolve()
    source_flash = run / "main-direct-before-first.flash"
    image = run / "attempt-1.bin"
    if not (run / "home.state").is_file() or not source_flash.is_file() or not image.is_file():
        raise RuntimeError("need Home state, matching pre-first flash, and linked image")
    sizes = (64, 262_144, image.stat().st_size)
    results = [request(run, source_flash, size, mark_payload=(size == 64))
               for size in sizes]
    if (not results[0]["succeeded"] or not results[1]["succeeded"] or
            results[2]["succeeded"] or results[0]["handle"] != f"0x{HANDLE:08x}" or
            results[0]["handle_first_word"] == "0x00000000"):
        raise RuntimeError(f"unexpected arena result: {results}")
    elf = run / "attempt-1.elf"
    app_entry = symbol(elf, "evo_app_main")
    bss_start, bss_end = symbol(elf, "__bss_start"), symbol(elf, "__bss_end")
    lifecycle = lifetime(run, app_entry)
    moved_data = int(lifecycle["at_native_entry"]["data_pointer"], 16)
    if not bss_start <= moved_data <= bss_end - 4:
        raise RuntimeError(f"moved OS object is outside linked BSS: 0x{moved_data:08x}")
    report = {"os_version": "7.1.0.4421", "diagnostic_only": True,
              "method": "GDB register injection into saved emulator Home state",
              "allocator_wrapper": f"0x{ALLOC:08x}",
              "bundle_sha256": digest(BUNDLE),
              "home_state_sha256": digest(run / "home.state"),
              "source_flash_sha256": digest(source_flash),
              "image_sha256": digest(image),
              "image_bytes": image.stat().st_size, "results": results,
              "bss_range": [f"0x{bss_start:08x}", f"0x{bss_end:08x}"],
              "lifetime": lifecycle,
              "conclusion": "The full image does not fit the handle arena. The OS moves the handle's data before SmartPad's native entry, then the diagnostic's fixed BSS clears the moved data.",
              "hardware_ready": False}
    (run / "os-arena-summary.json").write_text(json.dumps(report, indent=2) + "\n",
                                                 encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
