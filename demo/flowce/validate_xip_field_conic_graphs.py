"""Replay original FlowCE slope-field and implicit-conic graphs in the Evo guest."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from PIL import Image

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state
from demo.flowce.validate_xip_archive_session import checked, guest
from demo.flowce.validate_xip_on_irq import symbol

CASES = {
    "field": {
        "expression": "plotfield(X)",
        "stages": (("template", "graph wait=300 down down down enter wait=300 "
                    "down enter wait=300", 700_000_000),),
        "evaluate": "xton enter wait=600",
        "plot_sha256": "42e9b1ae31cd8f1c0a44d0ccab94d28fb4b6aa4f4363b4f3cc974d50bd508c3d",
        "kind": 3,
        "functions": 1,
        "groups": 0,
        "field_segments": 165,
    },
    "conic": {
        "expression": "plot(X^2+y^2=4,X)",
        "stages": (("template", "graph wait=300 down down down enter wait=300 "
                    "enter wait=300", 700_000_000),
                   ("expression", "xton square add alpha 1 square trace down "
                    "down down enter 4 wait=300", 550_000_000),
                   ("variable", "enter wait=300", 350_000_000)),
        "evaluate": "xton enter wait=600",
        "plot_sha256": "0f17e350267814c43d8ec5e199f20e216a6d832bb97009a48ad22055c7d0178b",
        "kind": 0,
        "functions": 2,
        "groups": 1,
        "blue_pixels": 1090,
        "blue_box": (81, 38, 238, 194),
    },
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
        raise RuntimeError("requires the validated OS-owned XIP FlowEVO image")
    elf = run / "attempt-0.elf"
    actual_data = int(startup["actual_data_base"], 16)
    linked_data = int(startup["linked_data_base"], 16)
    actual_code = int(startup["archive_address"], 16)
    linked_code = int(startup["linked_address"], 16)
    graph_entry = symbol(elf, "_Z17focus_graph_inputPKc") + actual_code - linked_code
    executable = (run / "attempt-0.bin").read_bytes()
    outcomes = {}

    for name, spec in CASES.items():
        flash = run / f"{name}-graph-verify.flash"
        shutil.copyfile(run / "main-direct-third.flash", flash)
        source = run / "main-direct-third.state"

        def read(state: pathlib.Path, symbol_name: str, stage: str) -> int:
            address = actual_data + symbol(elf, symbol_name) - linked_data
            raw = dump_state(state, flash, address, address + 4,
                             run / f"{name}-graph-{stage}-{symbol_name}.bin")
            return int.from_bytes(raw, "little")

        before = read(source, "evo_diagnostic_missing_calls", "before")
        state = source
        for stage, keys, cycles in spec["stages"]:
            state = guest(run, f"{name}-verify-{stage}", flash, state, keys, cycles)
        graph_state = run / f"{name}-graph-verify.state"
        screenshot = run / f"{name}-graph-verify.png"
        trace_log = run / f"{name}-graph-native-trace.log"
        log = checked([str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
                       "--load-state", str(state), "--keys", spec["evaluate"],
                       "--max-cycles", "800000000", "--trace-range",
                       f"{graph_entry:08x}..{graph_entry + 0x80:08x}",
                       "--screenshot", str(screenshot), "--save-state",
                       str(graph_state)], trace_log)
        if f"{graph_entry:08x}:" not in log:
            raise RuntimeError(f"{name}: original graph entry was not traced")
        with Image.open(screenshot) as image:
            rgb = image.convert("RGB")
            plot_sha = hashlib.sha256(rgb.crop((0, 16, 320, 218)).tobytes()).hexdigest()
            blue = [(x, y) for y in range(16, 218) for x in range(320)
                    if (lambda c: c[2] > 130 and c[2] > c[0] + 50 and
                        c[2] > c[1] + 25)(rgb.getpixel((x, y)))]
        if plot_sha != spec["plot_sha256"]:
            raise RuntimeError(f"{name}: reviewed plot changed: {plot_sha}")
        if "blue_pixels" in spec:
            box = (min(x for x, _ in blue), min(y for _, y in blue),
                   max(x for x, _ in blue), max(y for _, y in blue))
            if len(blue) != spec["blue_pixels"] or box != spec["blue_box"]:
                raise RuntimeError(f"{name}: conic pixels changed: {len(blue)}, {box}")
        kind = read(graph_state, "_ZL5KIND_", "result")
        functions = read(graph_state, "_ZL2NF", "result")
        groups = read(graph_state, "_ZL3NGR", "result")
        segments = read(graph_state, "_ZL4nfs_", "result")
        after = read(graph_state, "evo_diagnostic_missing_calls", "result")
        if ((kind, functions, groups) !=
                (spec["kind"], spec["functions"], spec["groups"]) or
                segments != spec.get("field_segments", 0) or after != before):
            raise RuntimeError(f"{name}: native graph state or placeholder count differs")
        if flash.read_bytes()[actual_code + 16:actual_code + 16 + len(executable)] != executable:
            raise RuntimeError(f"{name}: Archive executable changed")

        closed = guest(run, f"{name}-verify-close", flash, graph_state,
                       "clear wait=300", 350_000_000)
        subprocess.run([sys.executable, str(pathlib.Path(__file__).with_name(
            "probe_main_quit.py")), str(run), "--start-flash", str(flash),
            "--start-state", str(closed)], cwd=ROOT, check=True,
            stdout=subprocess.DEVNULL)
        quit_result = json.loads((run / "quit-summary.json").read_text())
        if not (quit_result["upstream_quit_to_original_smartpad"] and
                quit_result["os_allocator_lifecycle"]["firmware_release_traced"] and
                quit_result["aircr_resets"] == 0):
            raise RuntimeError(f"{name}: Quit did not restore SmartPad and OS RAM")
        outcomes[name] = {"input": spec["expression"], "graph_kind": kind,
                          "native_functions": functions, "color_groups": groups,
                          "field_segments": segments, "plot_pixels_sha256": plot_sha,
                          "blue_pixels": len(blue),
                          "native_entry_traced": True,
                          "placeholder_calls_before": before,
                          "placeholder_calls_after": after,
                          "guest_reset_count": 0,
                          "normal_quit_and_os_release": True}

    report = {"firmware_version": "7.1.0.4421",
              "diagnostic_only": True,
              "physical_hardware_tested": False,
              "image_sha256": hashlib.sha256(executable).hexdigest(),
              "native_focus_graph_input_entry": f"0x{graph_entry:08x}",
              "cases": outcomes}
    (run / "field-conic-graphs.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
