"""Replay original FlowCE polar and parametric plots in the callback image."""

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

from demo.flowce.audit_main_memory import dump_state
from demo.flowce.validate_xip_archive_session import guest
from demo.flowce.validate_xip_on_irq import symbol

REFERENCE = {
    "polar": {
        "kind": 2, "groups": 1, "functions": 1,
        "blue_pixels": 1146, "blue_box": [78, 35, 241, 197],
        "plot_sha256": "726df886ebadc58337d5d385b95d1dc5512d8d7107abaee0d531e184c5825566",
    },
    "parametric": {
        "kind": 1, "groups": 1, "functions": 2,
        "blue_pixels": 388, "blue_box": [147, 36, 173, 197],
        "plot_sha256": "7f141f894013132a8fadc8f1b4935f0f63d050ff3c144eeab7c55a9b7df9d994",
    },
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("callback_fiber_trial") and
            startup.get("xip_scan_trial") and startup.get("main1_traced")):
        raise RuntimeError("requires a running owned callback image")
    work = run / "callback-other-plots"
    work.mkdir(exist_ok=True)
    image = (run / "attempt-0.bin").read_bytes()
    archive = int(startup["archive_address"], 16)
    delta = int(startup["actual_data_base"], 16) - int(startup["linked_data_base"], 16)
    elf = run / "attempt-0.elf"

    def native(label: str, state: pathlib.Path, flash: pathlib.Path,
               name: str, fmt: str) -> int | float:
        address = symbol(elf, name) + delta
        raw = dump_state(state, flash, address, address + struct.calcsize(fmt),
                         work / f"{label}-{name}.bin")
        return struct.unpack(fmt, raw)[0]

    def word(label: str, state: pathlib.Path, flash: pathlib.Path,
             address: int) -> int:
        raw = dump_state(state, flash, address, address + 4,
                         work / f"{label}-{address:08x}.bin")
        return int.from_bytes(raw, "little")

    def plot(label: str) -> dict:
        screenshot = work / f"archive-xip-{label}-graph.png"
        with Image.open(screenshot) as source:
            rgb = source.convert("RGB")
            # The OS battery/status icon differs across guest launches.
            plot_hash = hashlib.sha256(rgb.crop((0, 28, 320, 218)).tobytes()).hexdigest()
            blue = [(x, y) for y in range(28, 218) for x in range(320)
                    if (lambda color: color[2] > 130 and
                        color[2] > color[0] + 50 and
                        color[2] > color[1] + 25)(rgb.getpixel((x, y)))]
        box = [min(x for x, _ in blue), min(y for _, y in blue),
               max(x for x, _ in blue), max(y for _, y in blue)]
        return {"plot_sha256": plot_hash, "blue_pixels": len(blue),
                "blue_box": box,
                "screen_sha256": hashlib.sha256(screenshot.read_bytes()).hexdigest()}

    report = {}
    for label in ("polar", "parametric"):
        flash = work / f"{label}.flash"
        shutil.copyfile(run / "before-smartpad.flash", flash)
        source = run / "startup-progress-0.state"
        before = native(label + "-before", source, flash,
                        "evo_diagnostic_missing_calls", "<I")
        if label == "polar":
            template = guest(work, "polar-template", flash, source,
                             "5 wait=300 graph wait=300 down down down enter wait=300 "
                             "right right enter wait=300", 1_200_000_000)
            radius = guest(work, "polar-radius", flash, template,
                           "2 enter wait=300", 350_000_000)
            symbols = guest(work, "polar-symbols", flash, radius,
                            "trace wait=300", 350_000_000)
            theta = guest(work, "polar-theta", flash, symbols,
                          "right right right enter wait=300", 350_000_000)
            graph = guest(work, "polar-graph", flash, theta,
                          "enter wait=600", 800_000_000)
        else:
            template = guest(work, "parametric-template", flash, source,
                             "5 wait=300 graph wait=300 down down down enter wait=300 "
                             "right enter wait=300", 1_200_000_000)
            pair = guest(work, "parametric-pair", flash, template,
                         "alpha 4 comma alpha 4 square enter wait=300", 550_000_000)
            graph = guest(work, "parametric-graph", flash, pair,
                          "alpha 4 enter wait=600", 800_000_000)
        kind = native(label + "-graph", graph, flash, "_ZL5KIND_", "<I")
        groups = native(label + "-graph", graph, flash, "_ZL3NC_", "<I")
        functions = native(label + "-graph", graph, flash, "_ZL2NF", "<I")
        lo = native(label + "-graph", graph, flash, "_ZL3PT0", "<f")
        hi = native(label + "-graph", graph, flash, "_ZL3PT1", "<f")
        after = native(label + "-graph", graph, flash,
                       "evo_diagnostic_missing_calls", "<I")
        drawing = plot(label)
        expected = REFERENCE[label]
        if (kind, groups, functions) != (
                expected["kind"], expected["groups"], expected["functions"]):
            raise RuntimeError(f"{label} native graph type or curve count differs")
        if (lo != 0.0 or not 6.28318 < hi < 6.28319 or before != after or
                any(drawing[name] != expected[name] for name in
                    ("plot_sha256", "blue_pixels", "blue_box"))):
            raise RuntimeError(f"{label} native parameter range or plot differs")
        if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
            raise RuntimeError(f"{label} changed the executable Archive image")
        closed = guest(work, f"{label}-close", flash, graph,
                       "clear wait=300", 350_000_000)
        quit_state = guest(work, f"{label}-quit", flash, closed,
                           "yequ wait=300", 300_000_000)
        if (word(label + "-quit", quit_state, flash, 0x2009c798) != 0x71 or
                word(label + "-quit", quit_state, flash, 0x200a75e0) != 0x00674390 or
                word(label + "-quit", quit_state, flash, 0x2009b21c) != 0):
            raise RuntimeError(f"{label} Quit did not restore SmartPad and release RAM")
        if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
            raise RuntimeError(f"{label} Quit changed the executable Archive image")
        report[label] = {
            "graph_kind": kind, "curve_groups": groups,
            "native_functions": functions, "parameter_range": [lo, hi],
            **drawing, "placeholder_calls_before_after": [before, after],
            "normal_quit_released_allocation": True,
        }
    result = {
        "firmware_version": "7.1.0.4421", "emulator_only": True,
        "native_image_sha256": hashlib.sha256(image).hexdigest(),
        "plots": report, "guest_resets_each_step": 0,
        "physical_hardware": "untested", "evidence_dir": str(work),
    }
    (run / "callback-other-plots-summary.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
