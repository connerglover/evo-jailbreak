"""Replay original FlowCE graph tools through the full callback image."""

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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("callback_fiber_trial") and
            startup.get("xip_scan_trial") and startup.get("main1_traced")):
        raise RuntimeError("requires an owned callback image")
    work = run / "callback-graph-tools"
    work.mkdir(exist_ok=True)
    image = (run / "attempt-0.bin").read_bytes()
    archive = int(startup["archive_address"], 16)
    offset = int(startup["actual_data_base"], 16) - int(startup["linked_data_base"], 16)
    elf = run / "attempt-0.elf"
    base_flash = work / "base.flash"
    shutil.copyfile(run / "before-smartpad.flash", base_flash)

    def value(label: str, state: pathlib.Path, flash: pathlib.Path,
              name: str, fmt: str) -> int | float:
        address = symbol(elf, name) + offset
        raw = dump_state(state, flash, address,
                         address + struct.calcsize(fmt),
                         work / f"{label}-{name}.bin")
        return struct.unpack(fmt, raw)[0]

    def word(label: str, state: pathlib.Path, flash: pathlib.Path,
             address: int) -> int:
        raw = dump_state(state, flash, address, address + 4,
                         work / f"{label}-{address:08x}.bin")
        return int.from_bytes(raw, "little")

    def screen(label: str) -> pathlib.Path:
        return work / f"archive-xip-{label}.png"

    formula = guest(work, "formula", base_flash, run / "startup-progress-0.state",
                    "5 wait=300 xton square add 1 enter wait=300", 1_200_000_000)
    graph = guest(work, "graph", base_flash, formula,
                  "right right right enter wait=500", 700_000_000)
    if (value("graph", graph, base_flash, "_ZL4tang", "<B") != 0 or
            value("graph", graph, base_flash, "_ZL4mode", "<I") != 0):
        raise RuntimeError("graph did not start in pan mode with tangent off")
    missing_before = value("graph", graph, base_flash,
                           "evo_diagnostic_missing_calls", "<I")

    branches = {}
    for name in ("tangent", "points", "area", "derivative"):
        branch = work / f"{name}.flash"
        shutil.copyfile(base_flash, branch)
        branches[name] = branch
    tangent_menu = guest(work, "tangent-menu", branches["tangent"], graph,
                         "graph wait=300", 400_000_000)
    tangent = guest(work, "tangent", branches["tangent"], tangent_menu,
                    "enter wait=300", 400_000_000)
    points_menu = guest(work, "points-menu", branches["points"], graph,
                        "zoom wait=300", 400_000_000)
    minimum = guest(work, "minimum", branches["points"], points_menu,
                    "down down down down enter wait=300", 400_000_000)
    area_form = guest(work, "area-form", branches["area"], graph,
                      "graph wait=300 down down down enter wait=300",
                      400_000_000)
    area_from = guest(work, "area-from", branches["area"], area_form,
                      "0 enter wait=300", 400_000_000)
    area = guest(work, "area-result", branches["area"], area_from,
                 "1 enter wait=300", 400_000_000)
    derivative = guest(work, "derivative", branches["derivative"], graph,
                       "graph wait=300 down down down down enter wait=500",
                       700_000_000)

    if not (value("tangent", tangent, branches["tangent"], "_ZL4tang", "<B") == 1 and
            value("tangent", tangent, branches["tangent"], "_ZL4mode", "<I") == 1 and
            value("tangent", tangent, branches["tangent"], "_ZL2tx", "<f") == 0 and
            value("minimum", minimum, branches["points"], "_ZL4mode", "<I") == 1 and
            value("minimum", minimum, branches["points"], "_ZL2tx", "<f") == 0):
        raise RuntimeError("tangent or local minimum native state differs")
    bounds = [value("area", area, branches["area"], name, "<f")
              for name in ("_ZL6area_a", "_ZL6area_b")]
    if bounds != [0.0, 1.0]:
        raise RuntimeError(f"area bounds differ: {bounds}")
    curves = [value("graph", graph, base_flash, "_ZL2NF", "<I"),
              value("derivative", derivative, branches["derivative"], "_ZL2NF", "<I")]
    color_groups = [value("graph", graph, base_flash, "_ZL3NGR", "<I"),
                    value("derivative", derivative, branches["derivative"], "_ZL3NGR", "<I")]

    def red_count(label: str) -> int:
        with Image.open(screen(label)) as picture:
            pixels = picture.convert("RGB")
            return sum(1 for y in range(16, 218) for x in range(320)
                       if (lambda c: c[0] > 160 and c[0] > c[1] + 60 and
                           c[0] > c[2] + 60)(pixels.getpixel((x, y))))

    red = [red_count("graph"), red_count("derivative")]
    if curves != [1, 2] or color_groups != [1, 2] or red[0] != 0 or not 400 <= red[1] <= 500:
        raise RuntimeError(f"derivative graph differs: {curves}, {color_groups}, {red}")
    for label, state, flash in (("tangent", tangent, branches["tangent"]),
                                ("minimum", minimum, branches["points"]),
                                ("area", area, branches["area"]),
                                ("derivative", derivative, branches["derivative"])):
        if value(label, state, flash, "evo_diagnostic_missing_calls", "<I") != missing_before:
            raise RuntimeError(f"{label} used a placeholder service")
        if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
            raise RuntimeError(f"{label} modified the XIP image")

    quit_state = guest(work, "quit", branches["area"], area,
                       "yequ wait=300", 300_000_000)
    if (word("quit", quit_state, branches["area"], 0x2009c798) != 0x71 or
            word("quit", quit_state, branches["area"], 0x200a75e0) != 0x00674390 or
            word("quit", quit_state, branches["area"], 0x2009b21c) != 0):
        raise RuntimeError("graph tools Quit did not restore SmartPad or release RAM")
    labels = ("tangent-menu", "tangent", "points-menu", "minimum",
              "area-form", "area-from", "area-result", "derivative")
    hashes = {label: hashlib.sha256(screen(label).read_bytes()).hexdigest()
              for label in labels}
    if len(set(hashes.values())) != len(hashes):
        raise RuntimeError("graph tool screens did not differ")
    report = {
        "firmware_version": "7.1.0.4421", "emulator_only": True,
        "native_image_sha256": hashlib.sha256(image).hexdigest(),
        "tangent_at_x0": True, "local_minimum_at_x0": True,
        "area_bounds": bounds, "derivative_curves": curves,
        "derivative_color_groups": color_groups, "red_plot_pixels": red,
        "screens_sha256": hashes,
        "placeholder_service_calls_before_after": [missing_before, missing_before],
        "normal_quit_released_allocation": True, "guest_resets_each_step": 0,
        "physical_hardware": "untested", "evidence_dir": str(work),
    }
    (run / "callback-graph-tools-summary.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
