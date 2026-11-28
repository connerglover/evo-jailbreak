"""Replay a FlowCE ODE solution through its original graph Points menu."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import struct
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from PIL import Image

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state
from demo.flowce.validate_xip_archive_session import checked, guest
from demo.flowce.validate_xip_on_irq import symbol

PLOT_SHA256 = "d5fe741006615ce5ff00cc7b54ee3820cb2bca33b5dc9a60f17e076e27d8286d"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("xip_scan_trial") and startup.get("owned_work_trial") and
            startup.get("direct_poll") and startup["heap_bytes"] >= 200000 and
            not startup.get("oom_trial")):
        raise RuntimeError("requires the validated OS-owned XIP FlowEVO image")
    elf = run / "attempt-0.elf"
    actual_data = int(startup["actual_data_base"], 16)
    linked_data = int(startup["linked_data_base"], 16)
    actual_code = int(startup["archive_address"], 16)
    linked_code = int(startup["linked_address"], 16)
    solve_entry = symbol(elf, "_ZL9solve_odei") + actual_code - linked_code
    flash = run / "ode-solution.flash"
    shutil.copyfile(run / "main-direct-third.flash", flash)
    source = run / "main-direct-third.state"

    def read(state: pathlib.Path, name: str, label: str) -> bytes:
        address = actual_data + symbol(elf, name) - linked_data
        return dump_state(state, flash, address, address + 4,
                          run / f"ode-{label}-{name}.bin")

    before_missing = int.from_bytes(read(source, "evo_diagnostic_missing_calls",
                                         "before"), "little")
    template = guest(run, "ode-template", flash, source,
                     "graph wait=300 down down down enter wait=300 "
                     "down right enter wait=300", 700_000_000)
    field = guest(run, "ode-field", flash, template,
                  "xton enter wait=600", 800_000_000)
    if (int.from_bytes(read(field, "_ZL5KIND_", "field"), "little") != 3 or
            int.from_bytes(read(field, "_ZL3NC_", "field"), "little") != 0 or
            int.from_bytes(read(field, "_ZL4nfs_", "field"), "little") != 165):
        raise RuntimeError("plotode(X) did not start as a 165-segment field")
    points = guest(run, "ode-points", flash, field,
                   "zoom wait=300", 400_000_000)
    x_prompt = guest(run, "ode-x-prompt", flash, points,
                     "enter wait=300", 350_000_000)
    y_prompt = guest(run, "ode-y-prompt", flash, x_prompt,
                     "0 enter wait=300", 350_000_000)
    solution_state = run / "ode-solution.state"
    screenshot = run / "ode-solution.png"
    trace_log = run / "ode-solution-native-trace.log"
    log = checked([str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
                   "--load-state", str(y_prompt), "--keys", "0 enter wait=600",
                   "--max-cycles", "800000000", "--trace-range",
                   f"{solve_entry:08x}..{solve_entry + 0x100:08x}",
                   "--screenshot", str(screenshot), "--save-state",
                   str(solution_state)], trace_log)
    if f"{solve_entry:08x}:" not in log:
        raise RuntimeError("original solve_ode native routine was not traced")
    with Image.open(screenshot) as image:
        plot_hash = hashlib.sha256(image.convert("RGB").crop(
            (0, 16, 320, 218)).tobytes()).hexdigest()
    if plot_hash != PLOT_SHA256:
        raise RuntimeError(f"ODE solution plot changed: {plot_hash}")
    kind = int.from_bytes(read(solution_state, "_ZL5KIND_", "solution"), "little")
    solutions = int.from_bytes(read(solution_state, "_ZL3NC_", "solution"), "little")
    field_segments = int.from_bytes(read(solution_state, "_ZL4nfs_", "solution"), "little")
    x0 = struct.unpack("<f", read(solution_state, "_ZL3SX0", "solution"))[0]
    y0 = struct.unpack("<f", read(solution_state, "_ZL3SY0", "solution"))[0]
    after_missing = int.from_bytes(read(solution_state,
                                        "evo_diagnostic_missing_calls",
                                        "solution"), "little")
    if ((kind, solutions, field_segments, x0, y0) != (3, 1, 165, 0.0, 0.0) or
            after_missing != before_missing):
        raise RuntimeError("native ODE solution or placeholder state differs")
    executable = (run / "attempt-0.bin").read_bytes()
    if flash.read_bytes()[actual_code + 16:actual_code + 16 + len(executable)] != executable:
        raise RuntimeError("ODE replay changed the Archive executable")
    closed = guest(run, "ode-close", flash, solution_state,
                   "clear wait=300", 350_000_000)
    subprocess.run([sys.executable, str(pathlib.Path(__file__).with_name(
        "probe_main_quit.py")), str(run), "--start-flash", str(flash),
        "--start-state", str(closed)], cwd=ROOT, check=True,
        stdout=subprocess.DEVNULL)
    quit_result = json.loads((run / "quit-summary.json").read_text())
    if not (quit_result["upstream_quit_to_original_smartpad"] and
            quit_result["os_allocator_lifecycle"]["firmware_release_traced"] and
            quit_result["aircr_resets"] == 0):
        raise RuntimeError("ODE replay did not quit and release OS memory")
    report = {"firmware_version": "7.1.0.4421",
              "diagnostic_only": True,
              "physical_hardware_tested": False,
              "input": "plotode(X), Points > Solution through (0,0)",
              "native_solve_ode_entry": f"0x{solve_entry:08x}",
              "native_entry_traced": True,
              "graph_kind": kind,
              "field_segments": field_segments,
              "solutions_before": 0,
              "solutions_after": solutions,
              "initial_point": [x0, y0],
              "plot_pixels_sha256": plot_hash,
              "placeholder_calls_before": before_missing,
              "placeholder_calls_after": after_missing,
              "guest_reset_count": 0,
              "normal_quit_and_os_release": True,
              "image_sha256": hashlib.sha256(executable).hexdigest()}
    (run / "ode-solution.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
