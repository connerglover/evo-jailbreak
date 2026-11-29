"""Replay original FlowCE slope field and implicit conic in callback mode."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from PIL import Image

from demo.flowce.audit_main_memory import dump_state
from demo.flowce.validate_xip_archive_session import guest
from demo.flowce.validate_xip_on_irq import symbol

REFERENCE = {
    "field": {
        "input": "plotfield(x)", "kind": 3, "functions": 1,
        "groups": 0, "segments": 165,
        "plot_sha256": "c1bfb83de7d714307015f4a526c8c57401c2b82073953d0fad56e27a1d49c5ab",
    },
    "conic": {
        "input": "plot(x^2+y^2=4,x)", "kind": 0,
        "functions": 2, "groups": 1, "segments": 0,
        "plot_sha256": "b04647ea8c00404febdcd11bb1b8ab6a0dc829936e83cabab1802ca909e52343",
        "blue_pixels": 1090, "blue_box": [81, 38, 238, 194],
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
    work = run / "callback-field-conic"
    work.mkdir(exist_ok=True)
    image = (run / "attempt-0.bin").read_bytes()
    archive = int(startup["archive_address"], 16)
    delta = int(startup["actual_data_base"], 16) - int(startup["linked_data_base"], 16)
    elf = run / "attempt-0.elf"

    def native(label: str, state: pathlib.Path, flash: pathlib.Path,
               name: str) -> int:
        address = symbol(elf, name) + delta
        raw = dump_state(state, flash, address, address + 4,
                         work / f"{label}-{name}.bin")
        return int.from_bytes(raw, "little")

    def word(label: str, state: pathlib.Path, flash: pathlib.Path,
             address: int) -> int:
        raw = dump_state(state, flash, address, address + 4,
                         work / f"{label}-{address:08x}.bin")
        return int.from_bytes(raw, "little")

    def pixels(label: str) -> dict:
        screenshot = work / f"archive-xip-{label}-graph.png"
        with Image.open(screenshot) as source:
            rgb = source.convert("RGB")
            plot_hash = hashlib.sha256(rgb.crop((0, 28, 320, 218)).tobytes()).hexdigest()
            blue = [(x, y) for y in range(28, 218) for x in range(320)
                    if (lambda color: color[2] > 130 and
                        color[2] > color[0] + 50 and
                        color[2] > color[1] + 25)(rgb.getpixel((x, y)))]
        result = {"plot_sha256": plot_hash,
                  "screen_sha256": hashlib.sha256(screenshot.read_bytes()).hexdigest(),
                  "blue_pixels": len(blue)}
        if blue:
            result["blue_box"] = [min(x for x, _ in blue), min(y for _, y in blue),
                                  max(x for x, _ in blue), max(y for _, y in blue)]
        return result

    outcomes = {}
    alpha_probe = {}
    for name, expected in REFERENCE.items():
        flash = work / f"{name}.flash"
        shutil.copyfile(run / "before-smartpad.flash", flash)
        source = run / "startup-progress-0.state"
        before = native(name + "-before", source, flash,
                        "evo_diagnostic_missing_calls")
        if name == "field":
            template = guest(work, "field-template", flash, source,
                             "5 wait=300 graph wait=300 down down down enter wait=300 "
                             "down enter wait=300", 1_200_000_000)
            graph = guest(work, "field-graph", flash, template,
                          "xton enter wait=600", 800_000_000)
        else:
            template = guest(work, "conic-template", flash, source,
                             "5 wait=300 graph wait=300 down down down enter wait=300 "
                             "enter wait=300", 1_200_000_000)
            alpha_flash = work / "alpha-probe.flash"
            shutil.copyfile(flash, alpha_flash)
            alpha_state = guest(work, "alpha-probe", alpha_flash, template,
                                "alpha 1 wait=300", 350_000_000)
            raw_token = native("alpha-probe", alpha_state, alpha_flash,
                               "evo_main_last_raw_key")
            flowce_code = native("alpha-probe", alpha_state, alpha_flash,
                                 "evo_input_last_code")
            unmapped = native("alpha-probe", alpha_state, alpha_flash,
                              "evo_input_unmapped")
            if (raw_token, flowce_code, unmapped) != (0xe818, ord("y"), 0):
                raise RuntimeError("callback Alpha+1 did not produce FlowCE lowercase y")
            alpha_probe = {"smartpad_token": f"0x{raw_token:04x}",
                           "flowce_code": flowce_code,
                           "unmapped_events": unmapped}
            expression = guest(work, "conic-expression", flash, template,
                               "xton square add alpha 1 square trace down down down "
                               "enter 4 wait=300", 550_000_000)
            variable = guest(work, "conic-variable", flash, expression,
                             "enter wait=300", 350_000_000)
            graph = guest(work, "conic-graph", flash, variable,
                          "xton enter wait=600", 800_000_000)
        kind = native(name + "-graph", graph, flash, "_ZL5KIND_")
        functions = native(name + "-graph", graph, flash, "_ZL2NF")
        groups = native(name + "-graph", graph, flash, "_ZL3NGR")
        segments = native(name + "-graph", graph, flash, "_ZL4nfs_")
        after = native(name + "-graph", graph, flash,
                       "evo_diagnostic_missing_calls")
        drawn = pixels(name)
        if ((kind, functions, groups, segments) !=
                (expected["kind"], expected["functions"],
                 expected["groups"], expected["segments"]) or
                drawn["plot_sha256"] != expected["plot_sha256"] or
                before != after):
            raise RuntimeError(f"{name} native graph or plotted pixels differ")
        if name == "conic" and (drawn["blue_pixels"] != expected["blue_pixels"] or
                                drawn.get("blue_box") != expected["blue_box"]):
            raise RuntimeError("conic circle pixel count or bounds differ")
        if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
            raise RuntimeError(f"{name} changed the executable Archive image")
        closed = guest(work, f"{name}-close", flash, graph,
                       "clear wait=300", 350_000_000)
        quit_state = guest(work, f"{name}-quit", flash, closed,
                           "yequ wait=300", 300_000_000)
        if (word(name + "-quit", quit_state, flash, 0x2009c798) != 0x71 or
                word(name + "-quit", quit_state, flash, 0x200a75e0) != 0x00674390 or
                word(name + "-quit", quit_state, flash, 0x2009b21c) != 0):
            raise RuntimeError(f"{name} Quit did not restore SmartPad and release RAM")
        if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
            raise RuntimeError(f"{name} Quit changed the executable Archive image")
        outcomes[name] = {
            "input": expected["input"], "graph_kind": kind,
            "native_functions": functions, "color_groups": groups,
            "field_segments": segments, **drawn,
            "placeholder_calls_before_after": [before, after],
            "normal_quit_released_allocation": True,
        }
    report = {
        "firmware_version": "7.1.0.4421", "emulator_only": True,
        "native_image_sha256": hashlib.sha256(image).hexdigest(),
        "cases": outcomes, "alpha_letter_probe": alpha_probe,
        "guest_resets_each_step": 0,
        "physical_hardware": "untested", "evidence_dir": str(work),
    }
    (run / "callback-field-conic-summary.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
