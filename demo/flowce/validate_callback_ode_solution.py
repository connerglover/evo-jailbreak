"""Replay original FlowCE ODE solution through the full callback image."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import struct
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from PIL import Image

from demo.flowce.audit_main_memory import BUNDLE, CLI, dump_state
from demo.flowce.validate_xip_archive_session import checked, guest
from demo.flowce.validate_xip_on_irq import symbol

PLOT_SHA256 = "25cd5a0c76aca757e8f741a0a415971d29548b704e952d22ef9e83383f4d6b60"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("callback_fiber_trial") and
            startup.get("xip_scan_trial") and startup.get("main1_traced")):
        raise RuntimeError("requires a running owned callback image")
    work = run / "callback-ode-solution"
    work.mkdir(exist_ok=True)
    image = (run / "attempt-0.bin").read_bytes()
    archive = int(startup["archive_address"], 16)
    data_delta = int(startup["actual_data_base"], 16) - int(startup["linked_data_base"], 16)
    code_delta = archive - int(startup["linked_address"], 16)
    elf = run / "attempt-0.elf"
    solve_entry = symbol(elf, "_ZL9solve_odei") + code_delta
    flash = work / "ode.flash"
    shutil.copyfile(run / "before-smartpad.flash", flash)

    def native(label: str, state: pathlib.Path, name: str, fmt: str) -> int | float:
        address = symbol(elf, name) + data_delta
        raw = dump_state(state, flash, address, address + struct.calcsize(fmt),
                         work / f"{label}-{name}.bin")
        return struct.unpack(fmt, raw)[0]

    def word(label: str, state: pathlib.Path, address: int) -> int:
        raw = dump_state(state, flash, address, address + 4,
                         work / f"{label}-{address:08x}.bin")
        return int.from_bytes(raw, "little")

    source = run / "startup-progress-0.state"
    before = native("before", source, "evo_diagnostic_missing_calls", "<I")
    template = guest(work, "template", flash, source,
                     "5 wait=300 graph wait=300 down down down enter wait=300 "
                     "down right enter wait=300", 1_200_000_000)
    field = guest(work, "field", flash, template,
                  "xton enter wait=600", 800_000_000)
    if ((native("field", field, "_ZL5KIND_", "<I"),
         native("field", field, "_ZL3NC_", "<I"),
         native("field", field, "_ZL4nfs_", "<I")) != (3, 0, 165)):
        raise RuntimeError("plotode(x) did not start as a 165-segment field")
    points = guest(work, "points", flash, field,
                   "zoom wait=300", 400_000_000)
    x_prompt = guest(work, "x-prompt", flash, points,
                     "enter wait=300", 350_000_000)
    y_prompt = guest(work, "y-prompt", flash, x_prompt,
                     "0 enter wait=300", 350_000_000)
    solution = work / "archive-xip-solution.state"
    screenshot = work / "archive-xip-solution.png"
    trace_log = work / "native-solve-ode.log"
    trace = checked([str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
                     "--load-state", str(y_prompt), "--keys", "0 enter wait=600",
                     "--max-cycles", "800000000", "--trace-range",
                     f"{solve_entry:08x}..{solve_entry + 0x100:08x}",
                     "--screenshot", str(screenshot), "--save-state",
                     str(solution)], trace_log)
    if f"{solve_entry:08x}:" not in trace:
        raise RuntimeError("native solve_ode routine was not traced")
    with Image.open(screenshot) as source_image:
        plot_hash = hashlib.sha256(source_image.convert("RGB").crop(
            (0, 28, 320, 218)).tobytes()).hexdigest()
    if plot_hash != PLOT_SHA256:
        raise RuntimeError("ODE solution plot differs from direct-mode reference")
    kind = native("solution", solution, "_ZL5KIND_", "<I")
    solutions = native("solution", solution, "_ZL3NC_", "<I")
    segments = native("solution", solution, "_ZL4nfs_", "<I")
    x0 = native("solution", solution, "_ZL3SX0", "<f")
    y0 = native("solution", solution, "_ZL3SY0", "<f")
    after = native("solution", solution, "evo_diagnostic_missing_calls", "<I")
    if ((kind, solutions, segments, x0, y0, before, after) !=
            (3, 1, 165, 0.0, 0.0, 1, 1)):
        raise RuntimeError("native ODE solution state or service count differs")
    if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
        raise RuntimeError("ODE graph changed the executable Archive image")
    closed = guest(work, "close", flash, solution,
                   "clear wait=300", 350_000_000)
    quit_state = guest(work, "quit", flash, closed,
                       "yequ wait=300", 300_000_000)
    if (word("quit", quit_state, 0x2009c798) != 0x71 or
            word("quit", quit_state, 0x200a75e0) != 0x00674390 or
            word("quit", quit_state, 0x2009b21c) != 0):
        raise RuntimeError("ODE Quit did not restore SmartPad and release RAM")
    if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
        raise RuntimeError("ODE Quit changed the executable Archive image")
    report = {
        "firmware_version": "7.1.0.4421", "emulator_only": True,
        "native_image_sha256": hashlib.sha256(image).hexdigest(),
        "input": "plotode(x), Points > Solution through (0,0)",
        "native_solve_ode_entry": f"0x{solve_entry:08x}",
        "native_entry_traced": True,
        "graph_kind": kind, "field_segments": segments,
        "solutions_before_after": [0, solutions],
        "initial_point": [x0, y0], "plot_sha256": plot_hash,
        "screen_sha256": hashlib.sha256(screenshot.read_bytes()).hexdigest(),
        "placeholder_calls_before_after": [before, after],
        "normal_quit_released_allocation": True,
        "guest_resets_each_step": 0, "physical_hardware": "untested",
        "evidence_dir": str(work),
    }
    (run / "callback-ode-solution-summary.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
