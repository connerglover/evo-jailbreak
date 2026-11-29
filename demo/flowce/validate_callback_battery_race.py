"""Replay OS battery sampling against the emulator's synthetic comparator.

Requires the pinned battery-enabled callback build and an evo-cli with
--battery-cutoff and --gpio-state. This is emulator evidence only.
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

from demo.flowce.audit_main_memory import BUNDLE, CLI, dump_state
from demo.flowce.validate_xip_on_irq import symbol

IMAGE_SHA = "9c59a42a1d3ea859862271bcc25ee977e50225554b649653ef5614b480b52b0b"


def checked(command: list[str], stop: str) -> str:
    run = subprocess.run(command, capture_output=True, text=True, check=True)
    report = run.stdout + run.stderr
    if stop not in report or "resets: 0" not in report:
        raise RuntimeError(f"guest did not reach {stop}: {report[-800:]}")
    return report


def caller_lr(state: pathlib.Path, flash: pathlib.Path) -> tuple[int, str]:
    process = subprocess.Popen(
        [str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
         "--load-state", str(state), "--gdb", "0"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert process.stderr is not None
        line = process.stderr.readline()
        port = re.search(r"127[.]0[.]0[.]1:([0-9]+)", line)
        if not port:
            raise RuntimeError(f"GDB did not start: {line}")
        result = subprocess.run(
            ["arm-none-eabi-gdb", "-q", "-batch",
             "-ex", f"target remote 127.0.0.1:{port[1]}",
             "-ex", "info registers lr", "-ex", "detach"],
            capture_output=True, text=True, check=True)
        match = re.search(r"^lr\s+0x([0-9a-f]+)", result.stdout, re.M)
        if not match:
            raise RuntimeError(f"GDB did not report LR: {result.stdout[-500:]}")
        return int(match[1], 16), result.stdout
    finally:
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    source = args.run_dir.resolve()
    startup = json.loads((source / "startup-summary.json").read_text())
    elf = source / "attempt-0.elf"
    binary_hash = hashlib.sha256((source / "attempt-0.bin").read_bytes()).hexdigest()
    if binary_hash != IMAGE_SHA or not startup.get("battery_trial"):
        raise RuntimeError("requires the pinned battery-enabled callback image")
    work = source / "battery-race"
    work.mkdir(exist_ok=True)
    delta = int(startup["actual_data_base"], 16) - int(startup["linked_data_base"], 16)
    raw_at = symbol(elf, "evo_battery_raw") + delta
    reads_at = symbol(elf, "evo_battery_reads") + delta
    values = {}
    for rank in (7, 8):
        flash = work / f"rank-{rank}.flash"
        shutil.copyfile(source / "before-smartpad.flash", flash)
        entry = work / f"rank-{rank}-entry.state"
        report = checked(
            [str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
             "--load-state", str(source / "home.state"),
             "--battery-cutoff", str(rank),
             "--keys", "down down down right right enter wait=300",
             "--max-cycles", "450000000", "--break", "0x001051d0",
             "--save-state", str(entry)], "stop: breakpoint pc=0x001051d0")
        (work / f"rank-{rank}-entry.log").write_text(report)
        after = work / f"rank-{rank}-after.state"
        report = checked(
            [str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
             "--load-state", str(entry), "--battery-cutoff", str(rank),
             "--keys", "wait=300", "--max-cycles", "100000000",
             "--save-state", str(after)], "stop: cycle-limit")
        (work / f"rank-{rank}-after.log").write_text(report)
        raw = int.from_bytes(dump_state(after, flash, raw_at, raw_at + 4,
                                        work / f"rank-{rank}-raw.bin"), "little")
        reads = int.from_bytes(dump_state(after, flash, reads_at, reads_at + 4,
                                          work / f"rank-{rank}-reads.bin"), "little")
        values[rank] = {"raw": raw, "reads": reads}
    if values != {7: {"raw": 0, "reads": 1}, 8: {"raw": 5, "reads": 1}}:
        raise RuntimeError(f"unexpected native battery results: {values}")

    flash = work / "rank-7.flash"
    code4 = work / "rank-7-code4.state"
    report = checked(
        [str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
         "--load-state", str(work / "rank-7-entry.state"),
         "--battery-cutoff", "7", "--gpio-state", "--max-cycles", "10000000",
         "--break", "0x0010529a", "--save-state", str(code4)],
        "stop: breakpoint pc=0x0010529a")
    (work / "code4-before-delay.log").write_text(report)
    if "gpio: out=0x26 in=0xa26 dir=0x11a7" not in report:
        raise RuntimeError("firmware did not select threshold code 4 before delay")
    writer = work / "rank-7-overwrite.state"
    report = checked(
        [str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
         "--load-state", str(code4), "--battery-cutoff", "7",
         "--gpio-state", "--max-cycles", "10000000",
         "--watch-write", "0x40105000", "--save-state", str(writer)],
        "stop: watchpoint pc=0x0015cc74")
    (work / "threshold-overwrite.log").write_text(report)
    if "value=0x00000006" not in report or "gpio: out=0x6" not in report:
        raise RuntimeError("OS threshold overwrite did not reproduce")
    lr, gdb_report = caller_lr(writer, flash)
    (work / "threshold-writer-gdb.log").write_text(gdb_report)
    if lr != 0x00105453:
        raise RuntimeError(f"GPIO writer did not come from stock threshold helper: {lr:#x}")
    result = {
        "firmware_version": "7.1.0.4421",
        "image_sha256": binary_hash,
        "synthetic_comparator_ranks": values,
        "flowevo_threshold_before_delay": "0x00000026",
        "os_overwrite_output": "0x00000006",
        "writer_pc": "0x0015cc74",
        "writer_lr": f"0x{lr:08x}",
        "guest_resets": 0,
        "physical_hardware": "untested",
    }
    output = json.dumps(result, indent=2) + "\n"
    (work / "summary.json").write_text(output)
    print(output, end="")


if __name__ == "__main__":
    main()
