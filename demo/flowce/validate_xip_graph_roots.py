"""Replay FlowCE's graph zeros, minimum, and two-curve crossing in the Evo guest."""

from __future__ import annotations

import pathlib
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)  # The adjacent inspect.py must not shadow Python's stdlib.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import argparse
import hashlib
import json
import math
import shutil
import struct
import subprocess

from demo.flowce.audit_main_memory import ROOT, dump_state
from demo.flowce.validate_xip_archive_session import guest
from demo.flowce.validate_xip_on_irq import symbol


SCREENS = {
    "expression": "4f7f9bd7c1bd14deeb4198281d2b28e3307a0ff790b742948a09a9ed3f5c7d9f",
    "graph": "8eb6936f27b82050421aceae47e2cb0adc91010bbf48cfd784c47625ab01e86f",
    "points": "afa3d213e628a79ab3b7a9fe904a5e994cbf9c6bf0e6046e6cab280cacce36e7",
    "scroll": "3c6e386da0cbfe58255b669ce77d5d776664ea09c7f4781e134573c10796d31a",
    "zero-left": "823892fc23c1b2a4d105abc9193dd503552d66f1222dba2484bd7ad557d003ed",
    "minimum": "4b5e43f835a85d783cc1e010569ccc3c7150ee79b8420a4de4740aa94a21fed3",
    "zero-right": "81f288edcab3336176e0dcd1cfb042b8aa0c9f155dbc8ff77a5218fc50443201",
}

CROSSING_SCREENS = {
    "template": "d98f42df7107d4d384d1b26e2caf0cd8bfb100b3f80a776e6202fd2c33fb0a32",
    "list": "3cacf6436dda71ddff075b68644b37010941db2684067116606d18b5d4796f21",
    "graph": "8eb2838ac059870d09284f6d015e886f1d480d1d3897fc505050f8ec2795466a",
    "points": "4944b9ed69e1dc8019879a69ec0edd533141a8b18418fe5961a78f724651c27e",
    "scroll": "be280947d1f46a78bc1b75e91315f4ccd0acef9fd20c6d79f9423573824af9cb",
    "selected": "f65c5b78240da5380a5dd90dc0dc50e8788e1e45331a8867a3c2a2ea81d4c5e3",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("xip_scan_trial") and startup.get("owned_work_trial") and
            startup.get("direct_poll") and startup["heap_bytes"] >= 200000 and
            not startup.get("oom_trial")):
        raise RuntimeError("requires the validated owned XIP FlowEVO image")
    image = (run / "attempt-0.bin").read_bytes()
    actual = int(startup["actual_data_base"], 16)
    linked = int(startup["linked_data_base"], 16)
    archived = int(startup["archive_address"], 16)
    elf = run / "attempt-0.elf"

    def read(state: pathlib.Path, flash: pathlib.Path, address: int,
             count: int, label: str) -> bytes:
        return dump_state(state, flash, address, address + count,
                          run / f"graph-roots-{label}.bin")

    def data(state: pathlib.Path, flash: pathlib.Path, name: str,
             count: int, label: str) -> bytes:
        address = actual + symbol(elf, name) - linked
        return read(state, flash, address, count, f"{label}-{name}")

    source = run / "main-direct-third.state"
    flash = run / "graph-roots-stage.flash"
    shutil.copyfile(run / "main-direct-third.flash", flash)
    before = int.from_bytes(data(source, flash, "evo_diagnostic_missing_calls",
                                 4, "before"), "little")
    states = {}
    states["expression"] = guest(run, "graph-roots-expression", flash, source,
                                 "xton square sub 1 enter wait=300", 600_000_000)
    states["graph"] = guest(run, "graph-roots-graph", flash, states["expression"],
                            "right right right enter wait=300", 500_000_000)
    states["points"] = guest(run, "graph-roots-points", flash, states["graph"],
                             "zoom wait=300", 400_000_000)

    branches = {
        "zero-left": "down down down down enter wait=300",
        "minimum": "down down down down down enter wait=300",
        "zero-right": "down down down down down down enter wait=300",
        "scroll": "down down down down down down wait=300",
    }
    flashes = {"expression": flash, "graph": flash, "points": flash}
    for label, keys in branches.items():
        branch_flash = run / f"graph-roots-{label}.flash"
        shutil.copyfile(flash, branch_flash)
        flashes[label] = branch_flash
        states[label] = guest(run, f"graph-roots-{label}", branch_flash,
                              states["points"], keys, 500_000_000)

    for label, expected in SCREENS.items():
        screenshot = run / f"archive-xip-graph-roots-{label}.png"
        digest = hashlib.sha256(screenshot.read_bytes()).hexdigest()
        if digest != expected:
            raise RuntimeError(f"{label} screen changed: {digest}")
        log = (run / f"archive-xip-graph-roots-{label}.log").read_text()
        if "resets: 0" not in log or "stop: cycle-limit" not in log:
            raise RuntimeError(f"guest failed at {label}: {log[-300:]}")

    points = states["points"]
    count = int.from_bytes(data(points, flash, "_ZL2NK", 4, "points"), "little")
    address = int.from_bytes(data(points, flash, "_ZL2K_", 4, "points"), "little")
    if count != 3 or not 0x20000000 <= address < 0x20180000:
        raise RuntimeError(f"native key-point array invalid: count={count}, ptr={address:#x}")
    raw = read(points, flash, address, count * 44, "points-array")
    found = []
    for index in range(count):
        offset = index * 44
        x, y, parameter = struct.unpack_from("<fff", raw, offset)
        kind = raw[offset + 12]
        text = raw[offset + 20:offset + 44].split(b"\0", 1)[0].decode("ascii")
        if not math.isnan(parameter):
            raise RuntimeError("function key point unexpectedly has a parameter")
        found.append((x, y, kind, text))
    if found != [(-1.0, 0.0, 1, "(-1, 0)"),
                 (0.0, -1.0, 10, "(0, -1)"),
                 (1.0, 0.0, 1, "(1, 0)")]:
        raise RuntimeError(f"native root/minimum list differs: {found}")

    selected = {}
    for label, expected_x in (("zero-left", -1.0), ("minimum", 0.0),
                              ("zero-right", 1.0)):
        state, branch_flash = states[label], flashes[label]
        mode = int.from_bytes(data(state, branch_flash, "_ZL4mode", 4, label), "little")
        trace_x = struct.unpack("<f", data(state, branch_flash, "_ZL2tx", 4, label))[0]
        missing = int.from_bytes(data(state, branch_flash,
                                      "evo_diagnostic_missing_calls", 4, label), "little")
        if (mode, trace_x, missing) != (1, expected_x, before):
            raise RuntimeError(f"{label} trace differs: {mode}, {trace_x}, {missing}")
        selected[label] = {"mode": mode, "trace_x": trace_x}
    for branch_flash in flashes.values():
        if branch_flash.read_bytes()[archived + 16:archived + 16 + len(image)] != image:
            raise RuntimeError(f"graph roots changed executable Archive image: {branch_flash}")

    cleared = guest(run, "graph-roots-clear", flashes["zero-right"],
                    states["zero-right"], "clear wait=300", 350_000_000)
    subprocess.run([sys.executable, str(pathlib.Path(__file__).with_name(
        "probe_main_quit.py")), str(run), "--start-flash",
        str(flashes["zero-right"]), "--start-state", str(cleared)],
        cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    quit_result = json.loads((run / "quit-summary.json").read_text())
    if not (quit_result["upstream_quit_to_original_smartpad"] and
            quit_result["os_allocator_lifecycle"]["firmware_release_traced"] and
            quit_result["aircr_resets"] == 0):
        raise RuntimeError("graph root Quit did not release OS memory and SmartPad")

    crossing_flash = run / "graph-crossing-stage.flash"
    shutil.copyfile(run / "main-direct-third.flash", crossing_flash)
    crossing_states = {}
    state = source
    for label, keys, cycles in (
        ("template", "graph wait=300 down down down enter wait=300 enter wait=300", 700_000_000),
        ("list", "2nd sub xton comma xton square 2nd add wait=300", 600_000_000),
        ("graph", "enter wait=300 xton enter wait=600", 900_000_000),
        ("points", "zoom wait=500", 900_000_000),
        ("scroll", "down down down down down down wait=300", 500_000_000),
        ("selected", "enter wait=300", 500_000_000),
    ):
        state = guest(run, f"graph-crossing-{label}", crossing_flash, state,
                      keys, cycles)
        crossing_states[label] = state
        screenshot = run / f"archive-xip-graph-crossing-{label}.png"
        digest = hashlib.sha256(screenshot.read_bytes()).hexdigest()
        if digest != CROSSING_SCREENS[label]:
            raise RuntimeError(f"crossing {label} screen changed: {digest}")
        log = (run / f"archive-xip-graph-crossing-{label}.log").read_text()
        if "resets: 0" not in log or "stop: cycle-limit" not in log:
            raise RuntimeError(f"crossing guest failed at {label}: {log[-300:]}")

    crossing_points = crossing_states["points"]
    groups = int.from_bytes(data(crossing_points, crossing_flash, "_ZL3NGR", 4,
                                 "crossing-points"), "little")
    functions = int.from_bytes(data(crossing_points, crossing_flash, "_ZL2NF", 4,
                                    "crossing-points"), "little")
    crossing_count = int.from_bytes(data(crossing_points, crossing_flash, "_ZL2NK", 4,
                                         "crossing-points"), "little")
    crossing_address = int.from_bytes(data(crossing_points, crossing_flash, "_ZL2K_", 4,
                                           "crossing-points"), "little")
    if (groups, functions, crossing_count) != (2, 2, 3) or not 0x20000000 <= crossing_address < 0x20180000:
        raise RuntimeError("native two-curve graph/point counts or address differ")
    crossing_raw = read(crossing_points, crossing_flash, crossing_address,
                        crossing_count * 44, "crossing-array")
    crossing_found = []
    for index in range(crossing_count):
        offset = index * 44
        x, y, parameter = struct.unpack_from("<fff", crossing_raw, offset)
        kind, curve = crossing_raw[offset + 12:offset + 14]
        label = crossing_raw[offset + 20:offset + 44].split(b"\0", 1)[0].decode("ascii")
        if not math.isnan(parameter):
            raise RuntimeError("function crossing unexpectedly has a parameter")
        crossing_found.append((x, y, kind, curve, label))
    if crossing_found != [(0.0, 0.0, 35, 0, "(0, 0)"),
                          (0.0, 0.0, 11, 1, "(0, 0)"),
                          (1.0, 1.0, 32, 0, "(1, 1)")]:
        raise RuntimeError(f"native two-curve key points differ: {crossing_found}")
    mode = int.from_bytes(data(state, crossing_flash, "_ZL4mode", 4,
                               "crossing-selected"), "little")
    trace_x = struct.unpack("<f", data(state, crossing_flash, "_ZL2tx", 4,
                                        "crossing-selected"))[0]
    missing = int.from_bytes(data(state, crossing_flash,
                                  "evo_diagnostic_missing_calls", 4,
                                  "crossing-selected"), "little")
    if (mode, trace_x, missing) != (1, 1.0, before):
        raise RuntimeError(f"crossing selection differs: {mode}, {trace_x}, {missing}")
    if crossing_flash.read_bytes()[archived + 16:archived + 16 + len(image)] != image:
        raise RuntimeError("two-curve graph changed executable Archive image")

    crossing_cleared = guest(run, "graph-crossing-clear", crossing_flash,
                             state, "clear wait=300", 350_000_000)
    subprocess.run([sys.executable, str(pathlib.Path(__file__).with_name(
        "probe_main_quit.py")), str(run), "--start-flash", str(crossing_flash),
        "--start-state", str(crossing_cleared)],
        cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    crossing_quit = json.loads((run / "quit-summary.json").read_text())
    if not (crossing_quit["upstream_quit_to_original_smartpad"] and
            crossing_quit["os_allocator_lifecycle"]["firmware_release_traced"] and
            crossing_quit["aircr_resets"] == 0):
        raise RuntimeError("crossing Quit did not release OS memory and SmartPad")
    report = {"firmware_version": "7.1.0.4421", "physical_hardware_tested": False,
              "image_sha256": hashlib.sha256(image).hexdigest(),
              "input": "x^2-1 through the original FlowCE editor and Graph action",
              "native_points": [{"x": x, "y": y, "kind_bits": kind, "label": text}
                                for x, y, kind, text in found],
              "selected": selected, "screen_sha256": SCREENS,
              "two_curve_crossing": {
                  "input": "plot([x,x^2],x) through original Graph template and Points menu",
                  "native_groups": groups, "native_functions": functions,
                  "native_points": [
                      {"x": x, "y": y, "kind_bits": kind, "curve": curve, "label": label}
                      for x, y, kind, curve, label in crossing_found],
                  "selected_mode": mode, "selected_trace_x": trace_x,
                  "screen_sha256": CROSSING_SCREENS,
                  "normal_quit_and_os_release": True,
              },
              "placeholder_calls_before": before,
              "normal_quit_and_os_release": True, "guest_reset_count": 0}
    (run / "graph-roots-verify.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
