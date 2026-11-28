"""Replay original FlowCE tangent and key-point graph tools in the Evo guest."""

from __future__ import annotations

import pathlib
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import argparse
import hashlib
import json
import shutil
import struct
import subprocess
from PIL import Image

from demo.flowce.audit_main_memory import ROOT, dump_state
from demo.flowce.validate_xip_archive_session import guest
from demo.flowce.validate_xip_on_irq import symbol

SCREENS = {
    "menu": "86ed95b81922adefd7df6fb46ab78069164299c571ef61b1712ceec217df55dc",
    "tangent": "36c9bc8423d381f12ed9db992d4389962377cba7ccec842156c5d0be2653ace4",
    "points-menu": "fc2d3aaac4dd69ec90e0fc3b11ba08ace94f865aa49f98781eab5fd006d43fa5",
    "minimum": "caaf2b4ea81247fea3f15f605745c6724b95fdcd35bf3b03ca8b6bdb8f942221",
    "area-form": "85c1bc6c96273444801a921cec8bc655d9e4834fb6ed716fd826fee46df8c5dd",
    "area-from": "82db79f49a6ef38fb66dbe94803bcab51074de53b002dfd8f0c92b702fc4efc2",
    "area-result": "6561ab617b7cb8463cef35740b1ed5f5ffcf6f3d0544458cc4e5f20154650292",
    "derivative": "71f241a33a785168d67f7e8584152c091b0e615a002292422b940f3e14111a49",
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
    elf = run / "attempt-0.elf"
    actual = int(startup["actual_data_base"], 16)
    linked = int(startup["linked_data_base"], 16)

    def data(name: str) -> int:
        return actual + symbol(elf, name) - linked

    def read(state: pathlib.Path, flash: pathlib.Path, name: str,
             count: int, label: str) -> bytes:
        address = data(name)
        return dump_state(state, flash, address, address + count,
                          run / f"graph-tools-{label}-{name}.bin")

    source = run / "main-direct-third.state"
    flash = run / "graph-tools-stage.flash"
    shutil.copyfile(run / "main-direct-third.flash", flash)
    before = int.from_bytes(read(source, flash, "evo_diagnostic_missing_calls",
                                 4, "before"), "little")
    formula = guest(run, "graph-tools-formula", flash, source,
                    "xton square add 1 enter wait=300", 600_000_000)
    graph = guest(run, "graph-tools-graph", flash, formula,
                  "right right right enter wait=300", 500_000_000)
    if (read(graph, flash, "_ZL4tang", 1, "initial") != b"\0" or
            int.from_bytes(read(graph, flash, "_ZL4mode", 4, "initial"),
                           "little") != 0):
        raise RuntimeError("graph did not start in pan mode with tangent off")

    tangent_flash = run / "graph-tools-tangent.flash"
    points_flash = run / "graph-tools-points.flash"
    area_flash = run / "graph-tools-area.flash"
    derivative_flash = run / "graph-tools-derivative.flash"
    shutil.copyfile(flash, tangent_flash)
    shutil.copyfile(flash, points_flash)
    shutil.copyfile(flash, area_flash)
    shutil.copyfile(flash, derivative_flash)
    menu = guest(run, "graph-tools-menu", tangent_flash, graph,
                 "graph wait=300", 400_000_000)
    tangent = guest(run, "graph-tools-tangent", tangent_flash, menu,
                    "enter wait=300", 400_000_000)
    points = guest(run, "graph-tools-points-menu", points_flash, graph,
                   "zoom wait=300", 400_000_000)
    minimum = guest(run, "graph-tools-minimum", points_flash, points,
                    "down down down down enter wait=300", 400_000_000)
    area_form = guest(run, "graph-tools-area-form", area_flash, graph,
                      "graph wait=300 down down down enter wait=300", 400_000_000)
    area_from = guest(run, "graph-tools-area-from", area_flash, area_form,
                      "0 enter wait=300", 400_000_000)
    area = guest(run, "graph-tools-area-result", area_flash, area_from,
                 "1 enter wait=300", 400_000_000)
    derivative = guest(run, "graph-tools-derivative", derivative_flash, graph,
                       "graph wait=300 down down down down enter wait=500",
                       700_000_000)
    for label in SCREENS:
        screenshot = run / f"archive-xip-graph-tools-{label}.png"
        actual_sha = hashlib.sha256(screenshot.read_bytes()).hexdigest()
        if actual_sha != SCREENS[label]:
            raise RuntimeError(f"{label} screen changed: {actual_sha}")
    mode_tangent = int.from_bytes(read(tangent, tangent_flash, "_ZL4mode",
                                       4, "tangent"), "little")
    tx_tangent = struct.unpack("<f", read(tangent, tangent_flash,
                                           "_ZL2tx", 4, "tangent"))[0]
    mode_minimum = int.from_bytes(read(minimum, points_flash, "_ZL4mode",
                                       4, "minimum"), "little")
    tx_minimum = struct.unpack("<f", read(minimum, points_flash,
                                           "_ZL2tx", 4, "minimum"))[0]
    if (read(tangent, tangent_flash, "_ZL4tang", 1, "tangent") != b"\1" or
            mode_tangent != 1 or tx_tangent != 0 or
            mode_minimum != 1 or tx_minimum != 0):
        raise RuntimeError("tangent or key-point native state differs")
    area_a = struct.unpack("<f", read(area, area_flash,
                                      "_ZL6area_a", 4, "area"))[0]
    area_b = struct.unpack("<f", read(area, area_flash,
                                      "_ZL6area_b", 4, "area"))[0]
    if (area_a, area_b) != (0.0, 1.0):
        raise RuntimeError(f"area bounds differ: {area_a}, {area_b}")
    before_nf = int.from_bytes(read(graph, flash, "_ZL2NF", 4, "before"), "little")
    after_nf = int.from_bytes(read(derivative, derivative_flash, "_ZL2NF",
                                   4, "derivative"), "little")
    before_colors = int.from_bytes(read(graph, flash, "_ZL3NGR", 4, "before"), "little")
    after_colors = int.from_bytes(read(derivative, derivative_flash, "_ZL3NGR",
                                       4, "derivative"), "little")

    def red_pixels(label: str) -> int:
        with Image.open(run / f"archive-xip-graph-tools-{label}.png") as source_image:
            screen = source_image.convert("RGB")
            return sum(1 for y in range(16, 218) for x in range(320)
                       if (lambda color: color[0] > 160 and
                           color[0] > color[1] + 60 and
                           color[0] > color[2] + 60)(screen.getpixel((x, y))))

    red_before, red_after = red_pixels("graph"), red_pixels("derivative")
    if ((before_nf, after_nf, before_colors, after_colors) != (1, 2, 1, 2) or
            red_before != 0 or not 400 <= red_after <= 500):
        raise RuntimeError(f"derivative graph differs: curves {before_nf}->{after_nf}, "
                           f"colors {before_colors}->{after_colors}, "
                           f"red pixels {red_before}->{red_after}")
    for label, state, target in (("tangent", tangent, tangent_flash),
                                 ("minimum", minimum, points_flash),
                                 ("area", area, area_flash),
                                 ("derivative", derivative, derivative_flash)):
        missing = int.from_bytes(read(state, target,
                                      "evo_diagnostic_missing_calls", 4, label),
                                 "little")
        if missing != before:
            raise RuntimeError(f"{label} used placeholder service: {before}->{missing}")
    image = (run / "attempt-0.bin").read_bytes()
    archive = int(startup["archive_address"], 16)
    for target in (tangent_flash, points_flash, area_flash, derivative_flash):
        if target.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
            raise RuntimeError(f"graph tools changed the executable image: {target}")
    cleared = guest(run, "graph-tools-clear", area_flash, area,
                    "clear wait=300", 350_000_000)
    subprocess.run([sys.executable, str(pathlib.Path(__file__).with_name(
        "probe_main_quit.py")), str(run), "--start-flash", str(area_flash),
        "--start-state", str(cleared)], cwd=ROOT, check=True,
                   stdout=subprocess.DEVNULL)
    quit_result = json.loads((run / "quit-summary.json").read_text())
    if not (quit_result["upstream_quit_to_original_smartpad"] and
            quit_result["os_allocator_lifecycle"]["firmware_release_traced"] and
            quit_result["aircr_resets"] == 0):
        raise RuntimeError("graph tools Quit did not restore SmartPad and OS RAM")
    report = {"firmware_version": "7.1.0.4421", "diagnostic_only": True,
              "physical_hardware_tested": False,
              "image_sha256": hashlib.sha256(image).hexdigest(),
              "input": "x^2+1 through original FlowCE Graph action",
              "tangent_at_x0": {"enabled": True, "mode": mode_tangent,
                                 "trace_x": tx_tangent, "screen": "Tangent y=1"},
              "key_point": {"kind": "Local min", "mode": mode_minimum,
                            "trace_x": tx_minimum, "screen": "(0,1)"},
              "area_under_curve": {"bounds": [area_a, area_b],
                                   "screen": "Integral = 4/3"},
              "graph_derivative": {"curves_before": before_nf,
                                   "curves_after": after_nf,
                                   "color_groups_before": before_colors,
                                   "color_groups_after": after_colors,
                                   "red_plot_pixels_before": red_before,
                                   "red_plot_pixels_after": red_after,
                                   "expected_function": "y=2x"},
              "screen_sha256": SCREENS,
              "placeholder_calls_before": before,
              "placeholder_calls_after": before,
              "normal_quit_and_os_release": True,
              "guest_reset_count": 0}
    (run / "graph-tools-verify.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
