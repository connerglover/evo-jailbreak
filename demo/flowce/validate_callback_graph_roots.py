"""Replay FlowCE graph zeros and minimum in the Evo callback image."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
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
    work = run / "callback-graph-roots"
    work.mkdir(exist_ok=True)
    image = (run / "attempt-0.bin").read_bytes()
    archive = int(startup["archive_address"], 16)
    delta = int(startup["actual_data_base"], 16) - int(startup["linked_data_base"], 16)
    elf = run / "attempt-0.elf"
    base_flash = work / "base.flash"
    shutil.copyfile(run / "before-smartpad.flash", base_flash)

    def raw(label: str, state: pathlib.Path, flash: pathlib.Path,
            address: int, count: int) -> bytes:
        return dump_state(state, flash, address, address + count,
                          work / f"{label}-{address:08x}.bin")

    def native(label: str, state: pathlib.Path, flash: pathlib.Path,
               name: str, fmt: str) -> int | float:
        return struct.unpack(fmt, raw(label, state, flash,
                                      symbol(elf, name) + delta,
                                      struct.calcsize(fmt)))[0]

    expression = guest(work, "expression", base_flash,
                       run / "startup-progress-0.state",
                       "5 wait=300 xton square sub 1 enter wait=300", 1_200_000_000)
    graph = guest(work, "graph", base_flash, expression,
                  "right right right enter wait=500", 700_000_000)
    points = guest(work, "points", base_flash, graph,
                   "zoom wait=300", 400_000_000)
    before = native("graph", graph, base_flash,
                    "evo_diagnostic_missing_calls", "<I")
    count = native("points", points, base_flash, "_ZL2NK", "<I")
    pointer = native("points", points, base_flash, "_ZL2K_", "<I")
    if count != 3 or not 0x20000000 <= pointer < 0x20180000:
        raise RuntimeError(f"native point array invalid: {count}, {pointer:#x}")
    data = raw("points", points, base_flash, pointer, count * 44)
    found = []
    for index in range(count):
        offset = index * 44
        x, y, parameter = struct.unpack_from("<fff", data, offset)
        kind = data[offset + 12]
        label = data[offset + 20:offset + 44].split(b"\0", 1)[0].decode("ascii")
        if not math.isnan(parameter):
            raise RuntimeError("function point unexpectedly has a parameter")
        found.append([x, y, kind, label])
    if found != [[-1.0, 0.0, 1, "(-1, 0)"],
                 [0.0, -1.0, 10, "(0, -1)"],
                 [1.0, 0.0, 1, "(1, 0)"]]:
        raise RuntimeError(f"native zeros and minimum differ: {found}")

    selected = {}
    branches = {}
    for label, keys, expected in (
            ("zero-left", "down down down down enter wait=300", -1.0),
            ("minimum", "down down down down down enter wait=300", 0.0),
            ("zero-right", "down down down down down down enter wait=300", 1.0)):
        flash = work / f"{label}.flash"
        shutil.copyfile(base_flash, flash)
        branches[label] = flash
        state = guest(work, label, flash, points, keys, 500_000_000)
        mode = native(label, state, flash, "_ZL4mode", "<I")
        x = native(label, state, flash, "_ZL2tx", "<f")
        missing = native(label, state, flash,
                         "evo_diagnostic_missing_calls", "<I")
        if (mode, x, missing) != (1, expected, before):
            raise RuntimeError(f"{label} selection differs: {mode}, {x}, {missing}")
        selected[label] = {"mode": mode, "trace_x": x}
    for flash in (base_flash, *branches.values()):
        if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
            raise RuntimeError("graph points changed the native XIP image")
    quit_state = guest(work, "quit", branches["zero-right"],
                       work / "archive-xip-zero-right.state",
                       "yequ wait=300", 300_000_000)
    if (int.from_bytes(raw("quit", quit_state, branches["zero-right"],
                           0x2009c798, 4), "little") != 0x71 or
            int.from_bytes(raw("quit", quit_state, branches["zero-right"],
                               0x200a75e0, 4), "little") != 0x00674390 or
            int.from_bytes(raw("quit", quit_state, branches["zero-right"],
                               0x2009b21c, 4), "little") != 0):
        raise RuntimeError("graph points Quit did not restore SmartPad and release RAM")
    labels = ("expression", "graph", "points", "zero-left", "minimum", "zero-right")
    hashes = {label: hashlib.sha256(
        (work / f"archive-xip-{label}.png").read_bytes()).hexdigest()
        for label in labels}
    if len(set(hashes.values())) != len(hashes):
        raise RuntimeError("graph point screens did not differ")

    crossing_flash = work / "crossing.flash"
    shutil.copyfile(run / "before-smartpad.flash", crossing_flash)
    crossing_states = {}
    bracket_tokens = []
    state = run / "startup-progress-0.state"
    for label, keys, cycles in (
            ("template", "5 wait=300 graph wait=300 down down down enter wait=300 enter wait=300", 1_200_000_000),
            ("list", "2nd mul xton comma xton square 2nd sub wait=300", 600_000_000),
            ("graph", "enter wait=300 xton enter wait=600", 900_000_000),
            ("points", "zoom wait=500", 900_000_000),
            ("scroll", "down down down down down down wait=300", 500_000_000),
            ("selected", "enter wait=300", 500_000_000)):
        state = guest(work, f"cross-{label}", crossing_flash, state, keys, cycles)
        crossing_states[label] = state
        if label == "template":
            bracket_flash = work / "brackets.flash"
            shutil.copyfile(crossing_flash, bracket_flash)
            open_state = guest(work, "bracket-open", bracket_flash, state,
                               "2nd mul wait=300", 300_000_000)
            close_state = guest(work, "bracket-close", bracket_flash, open_state,
                                "2nd sub wait=300", 300_000_000)
            bracket_tokens = [
                native("bracket-open", open_state, bracket_flash,
                       "evo_main_last_raw_key", "<I"),
                native("bracket-close", close_state, bracket_flash,
                       "evo_main_last_raw_key", "<I")]
            if (bracket_tokens != [0xe40f, 0xe412] or
                    native("bracket-close", close_state, bracket_flash,
                           "evo_input_unmapped", "<I") != 0):
                raise RuntimeError("SmartPad shifted bracket tokens differ")
    crossing_points = crossing_states["points"]
    groups = native("cross-points", crossing_points, crossing_flash, "_ZL3NGR", "<I")
    functions = native("cross-points", crossing_points, crossing_flash, "_ZL2NF", "<I")
    crossing_count = native("cross-points", crossing_points, crossing_flash, "_ZL2NK", "<I")
    crossing_pointer = native("cross-points", crossing_points, crossing_flash, "_ZL2K_", "<I")
    if ((groups, functions, crossing_count) != (2, 2, 3) or
            not 0x20000000 <= crossing_pointer < 0x20180000):
        raise RuntimeError("two-curve graph or key-point array differs")
    crossing_data = raw("cross-points", crossing_points, crossing_flash,
                        crossing_pointer, crossing_count * 44)
    crossing_found = []
    for index in range(crossing_count):
        offset = index * 44
        x, y, parameter = struct.unpack_from("<fff", crossing_data, offset)
        kind, curve = crossing_data[offset + 12:offset + 14]
        label = crossing_data[offset + 20:offset + 44].split(b"\0", 1)[0].decode("ascii")
        if not math.isnan(parameter):
            raise RuntimeError("two-curve point unexpectedly has a parameter")
        crossing_found.append([x, y, kind, curve, label])
    if crossing_found != [[0.0, 0.0, 35, 0, "(0, 0)"],
                          [0.0, 0.0, 11, 1, "(0, 0)"],
                          [1.0, 1.0, 32, 0, "(1, 1)"]]:
        raise RuntimeError(f"two-curve key points differ: {crossing_found}")
    crossing_mode = native("cross-selected", state, crossing_flash, "_ZL4mode", "<I")
    crossing_x = native("cross-selected", state, crossing_flash, "_ZL2tx", "<f")
    crossing_missing = native("cross-selected", state, crossing_flash,
                              "evo_diagnostic_missing_calls", "<I")
    if (crossing_mode, crossing_x, crossing_missing) != (1, 1.0, before):
        raise RuntimeError("crossing selection or unresolved-service count differs")
    if crossing_flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
        raise RuntimeError("two-curve graph modified the native XIP image")
    crossing_quit = guest(work, "cross-quit", crossing_flash, state,
                          "yequ wait=300", 300_000_000)
    if (int.from_bytes(raw("cross-quit", crossing_quit, crossing_flash,
                           0x2009c798, 4), "little") != 0x71 or
            int.from_bytes(raw("cross-quit", crossing_quit, crossing_flash,
                               0x200a75e0, 4), "little") != 0x00674390 or
            int.from_bytes(raw("cross-quit", crossing_quit, crossing_flash,
                               0x2009b21c, 4), "little") != 0):
        raise RuntimeError("two-curve Quit did not restore SmartPad and release RAM")
    crossing_hashes = {label: hashlib.sha256(
        (work / f"archive-xip-cross-{label}.png").read_bytes()).hexdigest()
        for label in crossing_states}
    if len(set(crossing_hashes.values())) != len(crossing_hashes):
        raise RuntimeError("two-curve screens did not differ")
    report = {
        "firmware_version": "7.1.0.4421", "emulator_only": True,
        "native_image_sha256": hashlib.sha256(image).hexdigest(),
        "native_points": found, "selected": selected,
        "shifted_bracket_callback_tokens": [f"0x{token:04x}" for token in bracket_tokens],
        "screens_sha256": hashes,
        "two_curve_crossing": {
            "native_groups": groups, "native_functions": functions,
            "native_points": crossing_found,
            "selected_mode": crossing_mode, "selected_trace_x": crossing_x,
            "screens_sha256": crossing_hashes,
            "normal_quit_released_allocation": True,
        },
        "placeholder_service_calls_before_after": [before, before],
        "normal_quit_released_allocation": True, "guest_resets_each_step": 0,
        "physical_hardware": "untested", "evidence_dir": str(work),
    }
    (run / "callback-graph-roots-summary.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
