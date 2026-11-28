"""Check Evo OS angle selections against native FlowEVO/Giac trigonometry."""

from __future__ import annotations

import argparse
import json
import math
import pathlib
import re
import shutil
import struct
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.audit_main_memory import ROOT, dump_state
from demo.flowce.validate_xip_archive_session import guest

RAM_START, RAM_END = 0x20000000, 0x20145000
FLAGS = (0x200a89f8, 0x200a8a04, 0x200a8a10)
FIRMWARE_POINTERS = (0x0054f8a8, 0x0054ebd0, 0x0054f3ec)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup["direct_poll"] and startup["owned_work_trial"]):
        raise RuntimeError("requires an OS-owned direct keypad guest run")
    firmware = (run / "before-smartpad.flash").read_bytes()
    for address, offset in zip(FLAGS, FIRMWARE_POINTERS):
        if firmware[16 + offset:20 + offset] != address.to_bytes(4, "little"):
            raise RuntimeError(f"OS flash pointer at {offset:#x} changed")
    nm = subprocess.run(["arm-none-eabi-nm", str(run / "attempt-0.elf")],
                        cwd=ROOT, check=True, capture_output=True, text=True).stdout
    symbols = {}
    for name in ("Line", "Last_Line"):
        match = re.search(rf"^([0-9a-f]+) [A-Za-z] {name}$", nm, re.M)
        if not match:
            raise RuntimeError(f"missing guest symbol {name}")
        symbols[name] = (int(startup["actual_data_base"], 16) +
                         int(match[1], 16) - int(startup["linked_data_base"], 16))

    # All branches start from the same installed guest Home state and a copy
    # of its flash. The calculator MODE page sets actual OS state before the
    # native SmartPad callback starts, rather than changing Giac directly.
    sources = {}
    for mode in ("radian", "degree", "gradian"):
        flash = run / f"angle-{mode}.flash"
        shutil.copyfile(run / "before-smartpad.flash", flash)
        sources[mode] = (flash, run / "home.state")
    degree_flash, home = sources["degree"]
    mode_open = guest(run, "angle-os-mode", degree_flash, home,
                      "enter wait=300 mode wait=300", 600_000_000)
    degree_mode = guest(run, "angle-os-degree", degree_flash, mode_open,
                        "right enter wait=300 mode wait=300", 600_000_000)
    sources["degree"] = (degree_flash, guest(
        run, "angle-os-degree-home", degree_flash, degree_mode,
        "on wait=300", 300_000_000))
    grad_flash, home = sources["gradian"]
    grad_mode = guest(run, "angle-os-grad-start", grad_flash, home,
                      "enter wait=300 mode wait=300", 600_000_000)
    grad_degree = guest(run, "angle-os-grad-degree", grad_flash, grad_mode,
                        "right enter wait=300 mode wait=300", 600_000_000)
    grad_selected = guest(run, "angle-os-grad-selected", grad_flash, grad_degree,
                          "left enter wait=300 mode wait=300", 600_000_000)
    sources["gradian"] = (grad_flash, guest(
        run, "angle-os-grad-home", grad_flash, grad_selected,
        "on wait=300", 300_000_000))

    report = {"diagnostic_only": True, "os_version": "7.1.0.4421",
              "firmware_flag_pointers": [f"0x{a:08x}" for a in FLAGS],
              "firmware_pointer_offsets": [f"0x{o:08x}" for o in FIRMWARE_POINTERS],
              "modes": {}, "physical_hardware": "untested"}
    image = (run / "attempt-0.bin").read_bytes()
    archive = int(startup["archive_address"], 16)
    for mode, expected_flags, multiplier in (
            ("radian", (0, 0, 0), 1.0),
            ("degree", (0, 1, 0), math.pi / 180),
            ("gradian", (0, 0, 1), math.pi / 200)):
        flash, home = sources[mode]
        launch = guest(run, f"angle-{mode}-launch", flash, home,
                       "down down down right right enter wait=300", 450_000_000)
        console = guest(run, f"angle-{mode}-console", flash, launch,
                        "enter wait=500", 450_000_000)
        result = guest(run, f"angle-{mode}-result", flash, console,
                       "sin 1 decpnt rparen enter wait=500", 600_000_000)
        ram = dump_state(result, flash, RAM_START, RAM_END,
                         run / f"angle-{mode}-ram.bin")
        flags = tuple(ram[address - RAM_START] for address in FLAGS)
        if flags != expected_flags:
            raise RuntimeError(f"{mode}: OS angle indicators {flags} != {expected_flags}")

        def word(address: int) -> int:
            return struct.unpack_from("<I", ram, address - RAM_START)[0]

        count = word(symbols["Last_Line"])
        base = word(symbols["Line"])
        if count < 2 or count > 20 or not RAM_START <= base < RAM_END - 16 * count:
            raise RuntimeError(f"{mode}: invalid native history {count}, {base:#x}")
        rows = []
        for index in range(count):
            pointer = word(base + 16 * index)
            if not RAM_START <= pointer < RAM_END - 64:
                raise RuntimeError(f"{mode}: invalid history pointer {pointer:#x}")
            rows.append(ram[pointer - RAM_START:pointer - RAM_START + 64]
                        .split(b"\0", 1)[0].decode("ascii"))
        if rows[-2] != "sin(1.)":
            raise RuntimeError(f"{mode}: wrong entered expression: {rows}")
        actual = float(rows[-1])
        expected = math.sin(multiplier)
        if not math.isclose(actual, expected, abs_tol=1e-6):
            raise RuntimeError(f"{mode}: native sin(1.)={actual}, expected {expected}")
        if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
            raise RuntimeError(f"{mode}: executable changed during OS angle test")
        report["modes"][mode] = {"os_flags": list(flags), "console_rows": rows[-2:],
                                 "host_reference": expected, "result": actual,
                                 "screen": f"archive-xip-angle-{mode}-result.png"}
    (run / "angle-mode-summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
