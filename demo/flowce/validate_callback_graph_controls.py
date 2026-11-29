"""Exercise FlowEVO graph pan, zoom, trace, and Quit through guest keys.

This replay is emulator evidence for OS 7.1.0.4421, not a hardware claim.
"""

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

from demo.flowce.audit_main_memory import dump_state
from demo.flowce.validate_xip_archive_session import guest
from demo.flowce.validate_xip_on_irq import symbol


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("callback_fiber_trial") and
            startup.get("xip_scan_trial") and startup.get("main1_traced")):
        raise RuntimeError("requires an owned callback image")
    work = run / "callback-graph-controls"
    work.mkdir(exist_ok=True)
    flash = work / "graph.flash"
    shutil.copyfile(run / "before-smartpad.flash", flash)
    image = (run / "attempt-0.bin").read_bytes()
    archive = int(startup["archive_address"], 16)
    offset = int(startup["actual_data_base"], 16) - int(startup["linked_data_base"], 16)
    elf = run / "attempt-0.elf"

    def number(label: str, state: pathlib.Path, name: str) -> float:
        address = symbol(elf, name) + offset
        data = dump_state(state, flash, address, address + 4,
                          work / f"{label}-{name}.bin")
        return struct.unpack("<f", data)[0]

    def word(label: str, state: pathlib.Path, address: int) -> int:
        data = dump_state(state, flash, address, address + 4,
                          work / f"{label}-{address:08x}.bin")
        return int.from_bytes(data, "little")

    formula = guest(work, "formula", flash, run / "startup-progress-0.state",
                    "5 wait=300 xton square add 1 enter wait=300", 1_200_000_000)
    view = guest(work, "view", flash, formula,
                 "right right right enter wait=500", 700_000_000)
    pan = guest(work, "pan", flash, view,
                "+right wait=80 -right wait=300", 300_000_000)
    zoom = guest(work, "zoom", flash, view,
                 "+add wait=80 -add wait=300", 300_000_000)
    trace = guest(work, "trace", flash, view,
                  "alpha yequ wait=300", 300_000_000)
    trace_move = guest(work, "trace-move", flash, trace,
                       "+right wait=80 -right wait=300", 300_000_000)
    before_x0 = number("view", view, "_ZL3vx0")
    before_x1 = number("view", view, "_ZL3vx1")
    pan_x0 = number("pan", pan, "_ZL3vx0")
    zoom_x0 = number("zoom", zoom, "_ZL3vx0")
    zoom_x1 = number("zoom", zoom, "_ZL3vx1")
    trace_x = number("trace", trace, "_ZL2tx")
    moved_trace_x = number("trace-move", trace_move, "_ZL2tx")
    if not (abs(before_x0 + 10.0) < .001 and abs(before_x1 - 10.0) < .001 and
            pan_x0 > before_x0 + .1 and pan_x0 < before_x0 + 2 and
            zoom_x0 > before_x0 and zoom_x1 < before_x1 and
            abs((zoom_x1 - zoom_x0) / (before_x1 - before_x0) - .88) < .01 and
            moved_trace_x > trace_x + .01):
        raise RuntimeError("graph pan, zoom, or trace did not change native state")
    quit_state = guest(work, "quit", flash, pan,
                       "yequ wait=300", 300_000_000)
    if (word("quit", quit_state, 0x2009c798) != 0x71 or
            word("quit", quit_state, 0x200a75e0) != 0x00674390 or
            word("quit", quit_state, 0x2009b21c) != 0):
        raise RuntimeError("graph Quit did not restore SmartPad and release RAM")
    if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
        raise RuntimeError("graph replay changed the native Archive image")
    screens = {label: hashlib.sha256(
        (work / f"archive-xip-{label}.png").read_bytes()).hexdigest()
        for label in ("view", "pan", "zoom", "trace", "trace-move", "quit")}
    if len(set(screens.values())) != len(screens):
        raise RuntimeError("graph control screens did not differ")
    report = {
        "firmware_version": "7.1.0.4421", "emulator_only": True,
        "native_image_sha256": hashlib.sha256(image).hexdigest(),
        "view_x_bounds": [before_x0, before_x1],
        "pan_x0": pan_x0, "zoom_x_bounds": [zoom_x0, zoom_x1],
        "trace_x_before_after": [trace_x, moved_trace_x],
        "screens_sha256": screens, "normal_quit_released_allocation": True,
        "guest_resets_each_step": 0, "physical_hardware": "untested",
        "evidence_dir": str(work),
    }
    (run / "callback-graph-controls-summary.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
