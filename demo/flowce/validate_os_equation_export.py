"""Write guest OS Y equations through FlowEVO's original evaluation path."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import shutil
import struct
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cbor2
from PIL import Image

from demo.flowce.audit_main_memory import ROOT, dump_state
from demo.flowce.validate_xip_archive_named import named_records
from demo.flowce.validate_xip_archive_session import checked, guest

EVIDENCE = ROOT / "demo/flowce/evidence"
RAM_START, RAM_END = 0x200f0000, 0x20145000


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    functions = {"sin": "3fe417e811e40000", "asin": "40e417e811e40000",
                 "cos": "41e417e811e40000", "acos": "42e417e811e40000",
                 "tan": "43e417e811e40000", "atan": "44e417e811e40000",
                 "ln": "3be417e811e40000",
                 "exp": "3ce410e417e811e411e40000",
                 # The pinned Giac evaluator canonicalizes log10(X) before
                 # the OS writer sees it, so the native variable stores
                 # ln(X)/ln(10), not the editor's log template token.
                 "log": "3be417e811e42be43be402e401e411e40000"}
    parser.add_argument("--case", choices=("shrink", "expand", "new", "sqrt", "negative-sqrt", "fraction", "pi", "unsupported", "unsupported-nested-exp", *functions),
                        default="shrink")
    parser.add_argument("--slot", type=int, choices=range(1, 10), default=1,
                        help="Y slot for --case new (default: 1)")
    args = parser.parse_args()
    if args.slot != 1 and args.case != "new":
        parser.error("--slot currently applies only to --case new")
    run = args.run_dir.resolve()
    unsupported = args.case in ("unsupported", "unsupported-nested-exp")
    expand = args.case == "expand"
    fresh = args.case in ("new", "sqrt", "negative-sqrt", "fraction", "pi", *functions)
    label = ("os-equation-export-expand" if expand else
             "os-equation-export-new" if args.case == "new" else
             "os-equation-export-sqrt" if args.case == "sqrt" else
             "os-equation-export-negative-sqrt" if args.case == "negative-sqrt" else
             "os-equation-export-fraction" if args.case == "fraction" else
             "os-equation-export-pi" if args.case == "pi" else
             f"os-equation-export-{args.case}" if args.case in functions else
             f"os-equation-export-{args.case}" if unsupported else
             "os-equation-export")
    if args.case == "new" and args.slot != 1:
        label += f"-y{args.slot}"
    initial_resource = ("flowevo-os-equation-sin.cbor" if expand else
                        None if fresh else "flowevo-os-equation-y1.cbor")
    input_keys = ("2nd decpnt sto alpha 1 1 enter wait=500"
                  if args.case == "unsupported" else
                  "2nd ln sin xton rparen rparen sto alpha 1 1 enter wait=500"
                  if args.case == "unsupported-nested-exp" else
                  "2nd ln xton rparen sto alpha 1 1 enter wait=500"
                  if args.case == "exp" else
                  "trace enter sto alpha 1 1 enter wait=500"
                  if args.case == "pi" else
                  "2nd square 2 right sto alpha 1 1 enter wait=500"
                  if args.case == "sqrt" else
                  "sub 2nd square 2 right sto alpha 1 1 enter wait=500"
                  if args.case == "negative-sqrt" else
                  "1 div 2 right sto alpha 1 1 enter wait=500"
                  if args.case == "fraction" else
                  f"2nd {args.case[1:]} xton rparen sto alpha 1 1 enter wait=500"
                  if args.case in ("asin", "acos", "atan") else
                  f"{args.case} xton rparen sto alpha 1 1 enter wait=500"
                  if args.case in functions else
                  "xton square add 1 sto alpha 1 1 enter wait=500" if expand else
                  f"{args.slot} sto alpha 1 {args.slot} enter wait=500"
                  if args.case == "new" else "1 sto alpha 1 1 enter wait=500")
    expected_data = (bytes.fromhex("17e82ce403e428e402e40000")
                     if expand or unsupported else
                     bytes.fromhex("39e403e411e40000") if args.case == "sqrt" else
                     bytes.fromhex("2ee439e403e411e40000")
                     if args.case == "negative-sqrt" else
                     bytes.fromhex("02e42be403e40000")
                     if args.case == "fraction" else
                     bytes.fromhex("0de40000") if args.case == "pi" else
                     bytes.fromhex(functions[args.case]) if args.case in functions else
                     bytes((1 + args.slot, 0xe4, 0, 0)) if args.case == "new" else
                     bytes.fromhex("02e40000"))
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("xip_scan_trial") and startup.get("owned_work_trial") and
            startup.get("direct_poll")):
        raise RuntimeError("requires an OS-owned direct-keypad XIP guest run")
    flash = run / f"{label}.flash"
    shutil.copyfile(run / "before-smartpad.flash", flash)
    checked(["cargo", "build", "--release", "--bin", "send_os_equation",
             "--bin", "export_os_equation"], run / "os-equation-export-build.log")
    sent = run / "home.state"
    if fresh:
        absent = subprocess.run([str(ROOT / "target/release/export_os_equation.exe"),
                                 str(flash), str(sent),
                                 str(run / f"{label}-before.cbor"),
                                 str(run / f"{label}-before-usb.state"),
                                 f"Y{args.slot}"],
                                cwd=ROOT, capture_output=True, text=True)
        (run / f"{label}-before-usb.log").write_text(absent.stdout + absent.stderr)
        if absent.returncode == 0 or 'Remote("NF")' not in absent.stderr:
            raise RuntimeError(f"expected empty Y{args.slot} to be absent from OS USB: {absent.stderr}")
    if initial_resource:
        sent = run / f"{label}-sent.state"
        send = checked([str(ROOT / "target/release/send_os_equation.exe"),
                        str(flash), str(EVIDENCE / initial_resource),
                        str(sent), "0", str(run / "home.state")],
                       run / f"{label}-send.log")
        if "guest resets=0" not in send:
            raise RuntimeError("initial OS Y1 transfer reset guest")
    launcher = (sent if fresh else
                guest(run, f"{label}-launcher", flash, sent,
                      "on wait=500", 300_000_000))
    splash = guest(run, f"{label}-splash", flash, launcher,
                   "down down down right right enter wait=300", 600_000_000)
    console = guest(run, f"{label}-console", flash, splash,
                    "5 wait=300", 600_000_000)
    evaluated = guest(run, f"{label}-evaluated", flash, console,
                      input_keys, 850_000_000)

    nm = subprocess.run(["arm-none-eabi-nm", str(run / "attempt-0.elf")],
                        cwd=ROOT, check=True, capture_output=True, text=True).stdout
    linked = int(startup["linked_data_base"], 16)
    actual = int(startup["actual_data_base"], 16)
    ram = dump_state(evaluated, flash, RAM_START, RAM_END,
                     run / f"{label}-ram.bin")

    def counter(name: str) -> int:
        match = re.search(rf"^([0-9a-f]+) [A-Za-z] {re.escape(name)}$", nm, re.M)
        if not match:
            raise RuntimeError(f"missing native symbol {name}")
        address = actual + int(match[1], 16) - linked
        return struct.unpack_from("<I", ram, address - RAM_START)[0]

    hits = counter("evo_os_equation_write_hits")
    failures = counter("evo_os_equation_write_failures")
    if ((hits, failures) != ((0, 1) if unsupported else (1, 0))):
        raise RuntimeError(f"native OS writer did not succeed: hits={hits} failures={failures}")

    # The OS USB transfer endpoint reports BZ while the native app owns the
    # SmartPad callback. FlowEVO's observed Quit chord returns to SmartPad.
    quit_keys = ("alpha lparen alpha square alpha rparen alpha rparen "
                 "enter wait=150" if unsupported or args.case == "exp" else
                 "+r1c5 +r1c4 wait=150 -r1c4 -r1c5")
    quit_state = guest(run, f"{label}-quit", flash, evaluated,
                       quit_keys, 350_000_000)
    output = run / f"{label}-y{args.slot}.cbor"
    exported = checked([str(ROOT / "target/release/export_os_equation.exe"),
                        str(flash), str(quit_state), str(output),
                        str(run / f"{label}-usb.state"), f"Y{args.slot}"],
                       run / f"{label}-usb.log")
    resource = cbor2.loads(output.read_bytes())
    if (resource.get("metaData", {}).get("type") != 7 or
            (not unsupported and resource["metaData"].get("flags") != 6) or
            resource.get("arraylen") != len(expected_data) // 2 or
            resource.get("size") != len(expected_data) or
            resource.get("data") != expected_data or
            "guest resets=0" not in exported):
        raise RuntimeError(f"guest USB did not read back OS Y{args.slot}: {resource!r}")
    if unsupported:
        shadow = [record for record in named_records(flash.read_bytes())
                  if record["filename"] == "EQY1"]
        if shadow:
            raise RuntimeError("unsupported OS expression left a conflicting EQY1 record")
        report = {
            "firmware_version": "7.1.0.4421",
            "emulator_only": True,
            "physical_hardware_tested": False,
            "case": args.case,
            "original_ui_action": ("FlowEVO evaluates i=>y1" if args.case == "unsupported"
                                   else "FlowEVO evaluates exp(sin(X))=>y1"),
            "native_write_hits": hits,
            "native_write_failures": failures,
            "os_y1_unchanged": resource["data"].hex(),
            "private_archive_shadow": False,
            "guest_reset_count": 0,
        }
        (EVIDENCE / f"flowevo-os-equation-export-{args.case}.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
        print(f"work_dir: {run}")
        return
    grid = guest(run, f"{label}-grid", flash, quit_state,
                 "on wait=300 yequ wait=500", 600_000_000)
    y_editor = guest(run, f"{label}-y-editor", flash, grid,
                     "enter wait=300 yequ wait=500", 600_000_000)
    y_screenshot = f"archive-xip-{label}-y-editor.png"
    if args.case == "new" and args.slot > 1:
        y_editor = guest(run, f"{label}-y-selected", flash, y_editor,
                         "down " * (args.slot - 1) + "wait=500", 800_000_000)
        y_screenshot = f"archive-xip-{label}-y-selected.png"
    graph = guest(run, f"{label}-graph", flash, y_editor,
                  "graph wait=500", 400_000_000)
    graph_image = Image.open(run / f"archive-xip-{label}-graph.png").convert("RGB")
    color_pixels = sum(
        1 for y in range(35, graph_image.height)
        for x in range(graph_image.width)
        if (lambda pixel: max(pixel) > 150 and max(pixel) - min(pixel) > 100)(
            graph_image.getpixel((x, y)))
    )
    # The OS palette includes black for Y3. A constant equation draws a
    # horizontal row 10 pixels per unit above the x axis (row 135), while
    # the axis itself is also a dark row. Check the expected row directly.
    expected_row = (135 - 10 * args.slot if args.case == "new" else
                    121 if args.case == "sqrt" else
                    149 if args.case == "negative-sqrt" else None)
    if args.case == "fraction":
        expected_row = 130
    horizontal_pixels = (
        sum(1 for x in range(graph_image.width)
            if min(graph_image.getpixel((x, expected_row))) < 235)
        if expected_row is not None else 0
    )
    minimum_graph_pixels = 40 if args.case in ("asin", "acos", "atan") else 300
    if (horizontal_pixels if expected_row is not None else color_pixels) < minimum_graph_pixels:
        raise RuntimeError(f"OS Graph did not draw the active Y{args.slot}: "
                           f"{horizontal_pixels} expected-row pixels, "
                           f"{color_pixels} colored pixels")
    report = {
        "firmware_version": "7.1.0.4421",
        "emulator_only": True,
        "physical_hardware_tested": False,
        "case": args.case,
        "slot": f"Y{args.slot}",
        "original_ui_action": ("FlowEVO evaluates X^(2)+1=>y1" if expand else
                               "FlowEVO evaluates sqrt(2)=>y1" if args.case == "sqrt" else
                               "FlowEVO evaluates -sqrt(2)=>y1"
                               if args.case == "negative-sqrt" else
                               "FlowEVO evaluates 1/2=>y1" if args.case == "fraction" else
                               "FlowEVO evaluates pi=>y1" if args.case == "pi" else
                               "FlowEVO evaluates log10(X)=>y1" if args.case == "log" else
                               f"FlowEVO evaluates {args.case}(X)=>y1"
                               if args.case in functions else
                               f"FlowEVO evaluates {args.slot}=>y{args.slot}"
                               if args.case == "new" else
                               "FlowEVO evaluates 1=>y1"),
        "source_os_equation": ("Y1=sin(X)" if expand else
                               f"Y{args.slot} empty OS slot" if fresh
                               else "Y1=X^2+1"),
        "written_os_equation": ("Y1=X^(2)+1" if expand else
                                "Y1=sqrt(2)" if args.case == "sqrt" else
                                "Y1=-sqrt(2)" if args.case == "negative-sqrt" else
                                "Y1=1/2" if args.case == "fraction" else
                                "Y1=pi" if args.case == "pi" else
                                "Y1=ln(X)/ln(10)" if args.case == "log" else
                                f"Y1={args.case}(X)" if args.case in functions else
                                f"Y{args.slot}={args.slot}" if args.case == "new" else "Y1=1"),
        "native_write_hits": hits,
        "native_write_failures": failures,
        "os_usb_before": "NF" if fresh else "preloaded Y1",
        "guest_usb_readback": resource["data"].hex(),
        "os_usb_flags": resource["metaData"]["flags"],
        "resource_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
        "y_editor_screenshot_sha256": hashlib.sha256(
            (run / y_screenshot).read_bytes()).hexdigest(),
        "graph_screenshot_sha256": hashlib.sha256(
            (run / f"archive-xip-{label}-graph.png").read_bytes()).hexdigest(),
        "os_graph_color_pixels": color_pixels,
        "os_graph_expected_row_pixels": horizontal_pixels if expected_row is not None else None,
        "guest_reset_count": 0,
    }
    report_name = ("flowevo-os-equation-export-expand.json" if expand else
                   "flowevo-os-equation-export-sqrt.json" if args.case == "sqrt" else
                   "flowevo-os-equation-export-negative-sqrt.json"
                   if args.case == "negative-sqrt" else
                   "flowevo-os-equation-export-fraction.json"
                   if args.case == "fraction" else
                   "flowevo-os-equation-export-pi.json" if args.case == "pi" else
                   f"flowevo-os-equation-export-{args.case}.json"
                   if args.case in functions else
                   f"flowevo-os-equation-export-new-y{args.slot}.json"
                   if args.case == "new" and args.slot != 1 else
                   "flowevo-os-equation-export-new.json" if args.case == "new" else
                   "flowevo-os-equation-export.json")
    (EVIDENCE / report_name).write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"work_dir: {run}")


if __name__ == "__main__":
    main()
