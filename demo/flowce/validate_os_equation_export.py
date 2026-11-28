"""Replace a guest OS Y1 through FlowEVO's original evaluation path."""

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
    parser.add_argument("--case", choices=("shrink", "expand", "new", "unsupported"),
                        default="shrink")
    args = parser.parse_args()
    run = args.run_dir.resolve()
    expand = args.case == "expand"
    label = ("os-equation-export-expand" if expand else
             "os-equation-export-new" if args.case == "new" else
             "os-equation-export-unsupported" if args.case == "unsupported" else
             "os-equation-export")
    initial_resource = ("flowevo-os-equation-sin.cbor" if expand else
                        None if args.case == "new" else "flowevo-os-equation-y1.cbor")
    input_keys = ("2nd square 2 right sto alpha 1 1 enter wait=500"
                  if args.case == "unsupported" else
                  "xton square add 1 sto alpha 1 1 enter wait=500" if expand else
                  "1 sto alpha 1 1 enter wait=500")
    expected_data = (bytes.fromhex("17e82ce403e428e402e40000")
                     if expand or args.case == "unsupported" else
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
    if args.case == "new":
        absent = subprocess.run([str(ROOT / "target/release/export_os_equation.exe"),
                                 str(flash), str(sent),
                                 str(run / f"{label}-before.cbor"),
                                 str(run / f"{label}-before-usb.state"), "Y1"],
                                cwd=ROOT, capture_output=True, text=True)
        (run / f"{label}-before-usb.log").write_text(absent.stdout + absent.stderr)
        if absent.returncode == 0 or 'Remote("NF")' not in absent.stderr:
            raise RuntimeError(f"expected empty Y1 to be absent from OS USB: {absent.stderr}")
    if initial_resource:
        sent = run / f"{label}-sent.state"
        send = checked([str(ROOT / "target/release/send_os_equation.exe"),
                        str(flash), str(EVIDENCE / initial_resource),
                        str(sent), "0", str(run / "home.state")],
                       run / f"{label}-send.log")
        if "guest resets=0" not in send:
            raise RuntimeError("initial OS Y1 transfer reset guest")
    launcher = (sent if args.case == "new" else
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
    if ((hits, failures) != ((0, 1) if args.case == "unsupported" else (1, 0))):
        raise RuntimeError(f"native OS writer did not succeed: hits={hits} failures={failures}")

    # The OS USB transfer endpoint reports BZ while the native app owns the
    # SmartPad callback. FlowEVO's observed Quit chord returns to SmartPad.
    quit_state = guest(run, f"{label}-quit", flash, evaluated,
                       "+r1c5 +r1c4 wait=150 -r1c4 -r1c5", 350_000_000)
    output = run / f"{label}-y1.cbor"
    exported = checked([str(ROOT / "target/release/export_os_equation.exe"),
                        str(flash), str(quit_state), str(output),
                        str(run / f"{label}-usb.state"), "Y1"],
                       run / f"{label}-usb.log")
    resource = cbor2.loads(output.read_bytes())
    if (resource.get("metaData", {}).get("type") != 7 or
            (args.case != "unsupported" and resource["metaData"].get("flags") != 6) or
            resource.get("arraylen") != len(expected_data) // 2 or
            resource.get("size") != len(expected_data) or
            resource.get("data") != expected_data or
            "guest resets=0" not in exported):
        raise RuntimeError(f"guest USB did not read back OS Y1: {resource!r}")
    if args.case == "unsupported":
        shadow = [record for record in named_records(flash.read_bytes())
                  if record["filename"] == "EQY1"]
        if shadow:
            raise RuntimeError("unsupported OS expression left a conflicting EQY1 record")
        report = {
            "firmware_version": "7.1.0.4421",
            "emulator_only": True,
            "physical_hardware_tested": False,
            "case": "unsupported",
            "original_ui_action": "FlowEVO evaluates sqrt(2)=>y1",
            "native_write_hits": hits,
            "native_write_failures": failures,
            "os_y1_unchanged": resource["data"].hex(),
            "private_archive_shadow": False,
            "guest_reset_count": 0,
        }
        (EVIDENCE / "flowevo-os-equation-export-unsupported.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
        print(f"work_dir: {run}")
        return
    grid = guest(run, f"{label}-grid", flash, quit_state,
                 "on wait=300 yequ wait=500", 600_000_000)
    y_editor = guest(run, f"{label}-y-editor", flash, grid,
                     "enter wait=300 yequ wait=500", 600_000_000)
    graph = guest(run, f"{label}-graph", flash, y_editor,
                  "graph wait=500", 400_000_000)
    graph_image = Image.open(run / f"archive-xip-{label}-graph.png").convert("RGB")
    blue_pixels = sum(
        1 for y in range(35, graph_image.height)
        for x in range(graph_image.width)
        if (lambda pixel: pixel[2] > 150 and pixel[2] > pixel[0] + 40 and
            pixel[2] > pixel[1] + 20)(graph_image.getpixel((x, y)))
    )
    if blue_pixels < 300:
        raise RuntimeError(f"OS Graph did not draw the active Y1: {blue_pixels} blue pixels")
    report = {
        "firmware_version": "7.1.0.4421",
        "emulator_only": True,
        "physical_hardware_tested": False,
        "case": args.case,
        "original_ui_action": ("FlowEVO evaluates X^(2)+1=>y1" if expand else
                               "FlowEVO evaluates 1=>y1"),
        "source_os_equation": ("Y1=sin(X)" if expand else
                               "Y1 empty OS slot" if args.case == "new" else "Y1=X^2+1"),
        "written_os_equation": "Y1=X^(2)+1" if expand else "Y1=1",
        "native_write_hits": hits,
        "native_write_failures": failures,
        "os_usb_before": "NF" if args.case == "new" else "preloaded Y1",
        "guest_usb_readback": resource["data"].hex(),
        "os_usb_flags": resource["metaData"]["flags"],
        "resource_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
        "y_editor_screenshot_sha256": hashlib.sha256(
            (run / f"archive-xip-{label}-y-editor.png").read_bytes()).hexdigest(),
        "graph_screenshot_sha256": hashlib.sha256(
            (run / f"archive-xip-{label}-graph.png").read_bytes()).hexdigest(),
        "os_graph_blue_pixels": blue_pixels,
        "guest_reset_count": 0,
    }
    report_name = ("flowevo-os-equation-export-expand.json" if expand else
                   "flowevo-os-equation-export-new.json" if args.case == "new" else
                   "flowevo-os-equation-export.json")
    (EVIDENCE / report_name).write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"work_dir: {run}")


if __name__ == "__main__":
    main()
