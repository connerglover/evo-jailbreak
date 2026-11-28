"""Replay FlowCE's original polar plot menu and native graph on the Evo guest."""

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

PLOT_SHA256 = "638a450badf1e2dce843fd7a68107b310144489bd19cdf360d7ddd33aa214b5e"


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
    flash = run / "polar-graph.flash"
    shutil.copyfile(run / "main-direct-third.flash", flash)
    source = run / "main-direct-third.state"

    def read(state: pathlib.Path, name: str, label: str) -> bytes:
        address = actual_data + symbol(elf, name) - linked_data
        return dump_state(state, flash, address, address + 4,
                          run / f"polar-{label}-{name}.bin")

    missing_before = int.from_bytes(read(source, "evo_diagnostic_missing_calls",
                                         "before"), "little")
    template = guest(run, "polar-template", flash, source,
                     "graph wait=300 down down down enter wait=300 "
                     "right right enter wait=300", 700_000_000)
    radius = guest(run, "polar-radius", flash, template,
                   "2 enter wait=300", 350_000_000)
    symbols = guest(run, "polar-symbols", flash, radius,
                    "trace wait=300", 350_000_000)
    theta = guest(run, "polar-theta", flash, symbols,
                  "right right right enter wait=300", 350_000_000)
    graph_entry = symbol(elf, "_Z17focus_graph_inputPKc") + actual_code - linked_code
    graph_state = run / "polar-graph.state"
    screenshot = run / "polar-graph.png"
    log_path = run / "polar-graph-native-trace.log"
    log = checked([str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
                   "--load-state", str(theta), "--keys", "enter wait=600",
                   "--max-cycles", "800000000", "--trace-range",
                   f"{graph_entry:08x}..{graph_entry + 0x80:08x}",
                   "--screenshot", str(screenshot), "--save-state",
                   str(graph_state)], log_path)
    if f"{graph_entry:08x}:" not in log:
        raise RuntimeError("original focus_graph_input native entry was not traced")
    screen_hash = hashlib.sha256(screenshot.read_bytes()).hexdigest()
    with Image.open(screenshot) as image:
        rgb = image.convert("RGB")
        # The OS battery/status icon can change; compare the plot area itself.
        plot_hash = hashlib.sha256(rgb.crop((0, 16, 320, 218)).tobytes()).hexdigest()
        if plot_hash != PLOT_SHA256:
            raise RuntimeError(f"polar plot differs from reviewed circle: {plot_hash}")
        blue = [(x, y) for y in range(16, 218) for x in range(320)
                if (lambda c: c[2] > 130 and c[2] > c[0] + 50 and
                    c[2] > c[1] + 25)(rgb.getpixel((x, y)))]
    box = (min(x for x, _ in blue), min(y for _, y in blue),
           max(x for x, _ in blue), max(y for _, y in blue))
    if len(blue) != 1146 or box != (78, 35, 241, 197):
        raise RuntimeError(f"polar circle pixels changed: {len(blue)}, {box}")

    kind = int.from_bytes(read(graph_state, "_ZL5KIND_", "graph"), "little")
    groups = int.from_bytes(read(graph_state, "_ZL3NC_", "graph"), "little")
    functions = int.from_bytes(read(graph_state, "_ZL2NF", "graph"), "little")
    lo = struct.unpack("<f", read(graph_state, "_ZL3PT0", "graph"))[0]
    hi = struct.unpack("<f", read(graph_state, "_ZL3PT1", "graph"))[0]
    missing_after = int.from_bytes(read(graph_state,
                                        "evo_diagnostic_missing_calls",
                                        "graph"), "little")
    if ((kind, groups, functions) != (2, 1, 1) or lo != 0.0 or
            not 6.28318 < hi < 6.28319 or missing_after != missing_before):
        raise RuntimeError("polar native state or placeholder count differs")
    executable = (run / "attempt-0.bin").read_bytes()
    if flash.read_bytes()[actual_code + 16:actual_code + 16 + len(executable)] != executable:
        raise RuntimeError("polar run changed the Archive executable")

    closed = guest(run, "polar-close", flash, graph_state,
                   "clear wait=300", 350_000_000)
    subprocess.run([sys.executable, str(pathlib.Path(__file__).with_name(
        "probe_main_quit.py")), str(run), "--start-flash", str(flash),
        "--start-state", str(closed)], cwd=ROOT, check=True,
        stdout=subprocess.DEVNULL)
    quit_result = json.loads((run / "quit-summary.json").read_text())
    if not (quit_result["upstream_quit_to_original_smartpad"] and
            quit_result["os_allocator_lifecycle"]["firmware_release_traced"] and
            quit_result["aircr_resets"] == 0):
        raise RuntimeError("polar graph did not quit and release OS memory")
    report = {"firmware_version": "7.1.0.4421",
              "diagnostic_only": True,
              "physical_hardware_tested": False,
              "input": "plotpolar(2,theta) via FlowCE More > Other plots",
              "native_focus_graph_input_entry": f"0x{graph_entry:08x}",
              "native_entry_traced": True,
              "graph_kind": kind,
              "curve_groups": groups,
              "native_functions": functions,
              "parameter_range": [lo, hi],
              "circle_blue_pixels": len(blue),
              "circle_bounding_box": box,
              "screen_sha256": screen_hash,
              "plot_pixels_sha256": plot_hash,
              "placeholder_calls_before": missing_before,
              "placeholder_calls_after": missing_after,
              "guest_reset_count": 0,
              "normal_quit_and_os_release": True,
              "image_sha256": hashlib.sha256(executable).hexdigest()}
    (run / "polar-graph.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
