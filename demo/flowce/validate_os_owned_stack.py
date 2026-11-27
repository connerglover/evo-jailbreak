"""Validate the opt-in OS-owned FlowEVO callback stack in the emulator.

Requires an EVO_MAIN_OS_STACK_TRIAL=1 main-direct run, followed by
probe_main_quit.py, probe_main_steps.py, and probe_main_graph_quit.py.
This does not validate the remaining fixed RAM or physical hardware.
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

ARENA_DESCRIPTOR = 0x2009B214
HANDLE = 0x2017D124
STACK_BYTES = 0x8000


def digest(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def guest_trace(run: pathlib.Path, label: str, source_flash: pathlib.Path,
                source_state: pathlib.Path, keys: str, cycles: int,
                start: int, end: int) -> str:
    flash = run / f"owned-stack-{label}.flash"
    shutil.copyfile(source_flash, flash)
    command = [str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
               "--load-state", str(source_state), "--keys", keys,
               "--max-cycles", str(cycles),
               "--trace-range", f"{start:08x}..{end:08x}"]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    output = result.stdout + result.stderr
    (run / f"owned-stack-{label}.log").write_text(output, encoding="utf-8")
    if result.returncode or "stop: cycle-limit" not in output or "resets: 0 (" not in output:
        raise RuntimeError(f"{label} guest replay failed: {output[-900:]}")
    return output


def active_stack(run: pathlib.Path) -> dict:
    process = subprocess.Popen(
        [str(CLI), "run", str(BUNDLE),
         "--flash-file", str(run / "main-direct-third.flash"),
         "--load-state", str(run / "main-direct-third.state"), "--gdb", "0"],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert process.stderr is not None
        line = process.stderr.readline()
        port = re.search(r"127\.0\.0\.1:(\d+)", line)
        if not port:
            raise RuntimeError(f"GDB rejected native state: {line.strip()}")
        commands = ["arm-none-eabi-gdb", "-q", "-batch",
                    "-ex", f"target remote 127.0.0.1:{port[1]}",
                    "-ex", "info registers pc sp",
                    "-ex", f"x/1wx 0x{ARENA_DESCRIPTOR + 8:08x}",
                    "-ex", f"x/1wx 0x{HANDLE:08x}",
                    "-ex", "detach"]
        result = subprocess.run(commands, cwd=ROOT, capture_output=True,
                                text=True, timeout=15)
        output = result.stdout + result.stderr
        (run / "owned-stack-active.gdb.txt").write_text(output, encoding="utf-8")
        if result.returncode:
            raise RuntimeError(f"GDB read failed: {output[-800:]}")

        def register(name: str) -> int:
            match = re.search(rf"^{name}\s+0x([0-9a-f]+)", result.stdout, re.M)
            if not match:
                raise RuntimeError(f"missing {name} register")
            return int(match[1], 16)

        def word(address: int) -> int:
            match = re.search(rf"^0x{address:08x}:\s+0x([0-9a-f]+)",
                              result.stdout, re.M)
            if not match:
                raise RuntimeError(f"missing word 0x{address:08x}")
            return int(match[1], 16)

        sp, data, slot = (register("sp"), word(HANDLE),
                          word(ARENA_DESCRIPTOR + 8))
        if not (data <= sp < data + STACK_BYTES and slot == data - 8):
            raise RuntimeError(f"native SP is outside OS allocation: {sp:#x}, {data:#x}")
        return {"sp": f"0x{sp:08x}", "handle": f"0x{HANDLE:08x}",
                "data_start": f"0x{data:08x}",
                "data_end": f"0x{data + STACK_BYTES:08x}",
                "category0_slot": f"0x{slot:08x}"}
    finally:
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def descriptor(run: pathlib.Path, state: str, flash: str, label: str) -> dict:
    raw = dump_state(run / state, run / flash,
                     ARENA_DESCRIPTOR, ARENA_DESCRIPTOR + 60,
                     run / f"owned-stack-{label}-descriptor.bin")
    word = lambda offset: int.from_bytes(raw[offset:offset + 4], "little")
    return {"category0_slot": f"0x{word(8):08x}",
            "handle_count": word(56)}


def require_report(run: pathlib.Path, name: str, fields: tuple[str, ...]) -> dict:
    report = json.loads((run / name).read_text(encoding="utf-8"))
    if not all(report.get(field) is True for field in fields) or report.get("aircr_resets") != 0:
        raise RuntimeError(f"{name} did not pass required checks")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.evidence_dir.resolve()
    for name in ("home.state", "main-direct-before-first.flash",
                 "main-direct-third.state", "main-direct-third.flash",
                 "quit-smartpad.state", "quit-smartpad.flash", "attempt-1.elf"):
        if not (run / name).is_file():
            raise RuntimeError(f"missing {name}; run the owned-stack main and Quit probes")
    alloc = guest_trace(run, "allocation", run / "main-direct-before-first.flash",
                        run / "home.state", "down down down right right enter wait=300",
                        450_000_000, 0x451020, 0x451040)
    released = guest_trace(run, "release", run / "main-direct-third.flash",
                           run / "main-direct-third.state",
                           "+r1c5 +r1c4 wait=150 -r1c4 -r1c5",
                           350_000_000, 0x44EC6C, 0x44ED32)
    if "N 00451020:" not in alloc or "N 0044ec6c:" not in released or \
            "N 0044ec9e:" not in released:
        raise RuntimeError("firmware allocation or release instructions were not traced")
    active = active_stack(run)
    before = descriptor(run, "home.state", "main-direct-before-first.flash", "home")
    after = descriptor(run, "quit-smartpad.state", "quit-smartpad.flash", "quit")
    if before != after or before["category0_slot"] != "0x00000000":
        raise RuntimeError(f"category 0 allocation was not released: {before}, {after}")
    quit_report = require_report(run, "quit-summary.json",
                                 ("upstream_quit_to_original_smartpad",
                                  "smartpad_quit_to_home", "reopen_screen_matches"))
    steps = require_report(run, "steps-summary.json",
                           ("native_focus_steps_traced", "integral_power_rule_traced",
                            "integral_returned_to_answer"))
    graph = require_report(run, "graph-quit-summary.json",
                           ("upper_heap_restored_after_quit", "smartpad_quit_and_reopen"))
    report = {"os_version": "7.1.0.4421", "diagnostic_only": True,
              "firmware_allocation_traced": True, "firmware_release_traced": True,
              "active_stack": active, "descriptor_before": before,
              "descriptor_after_quit": after,
              "upstream_quit_passed": quit_report["upstream_quit_to_original_smartpad"],
              "derivative_and_integral_steps_passed":
                  steps["native_focus_steps_traced"] and steps["integral_power_rule_traced"],
              "graph_quit_passed": graph["smartpad_quit_and_reopen"],
              "aircr_resets": 0, "hardware_ready": False,
              "bundle_sha256": digest(BUNDLE),
              "image_elf_sha256": digest(run / "attempt-1.elf")}
    (run / "owned-stack-summary.json").write_text(json.dumps(report, indent=2) + "\n",
                                                   encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
