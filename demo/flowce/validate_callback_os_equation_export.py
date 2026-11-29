"""Verify OS Y= export through the full SmartPad callback image in the emulator."""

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
from demo.flowce.validate_callback_owned_fiber import CLI, BUNDLE
from demo.flowce.validate_xip_archive_session import checked, guest
from tools.validate_launcher_hook import read_word

EVIDENCE = ROOT / "demo/flowce/evidence"
RAM_START, RAM_END = 0x200f0000, 0x20145000


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not all(startup.get(key) for key in (
            "callback_fiber_trial", "owned_pic_data_trial", "owned_work_trial",
            "xip_reloc_trial", "xip_scan_trial", "main1_traced")):
        raise RuntimeError("requires the full owned callback XIP image")
    if startup["fiber_state"] != 1:
        raise RuntimeError("callback is not waiting at the splash")
    nm = subprocess.run(["arm-none-eabi-nm", str(run / "attempt-0.elf")],
                        cwd=ROOT, check=True, capture_output=True, text=True).stdout
    linked = int(startup["linked_data_base"], 16)
    actual = int(startup["actual_data_base"], 16)

    def address(name: str) -> int:
        match = re.search(rf"^([0-9a-f]+) [A-Za-z] {re.escape(name)}$", nm, re.M)
        if not match:
            raise RuntimeError(f"image lacks OS equation symbol {name}")
        return actual + int(match[1], 16) - linked

    hits_at = address("evo_os_equation_write_hits")
    failures_at = address("evo_os_equation_write_failures")
    flash = run / "callback-os-equation-export.flash"
    shutil.copyfile(run / "before-smartpad.flash", flash)
    checked(["cargo", "build", "--release", "--bin", "export_os_equation"],
            run / "callback-os-equation-export-build.log")
    absent = subprocess.run([
        str(ROOT / "target/release/export_os_equation.exe"), str(flash),
        str(run / "home.state"), str(run / "callback-os-equation-before.cbor"),
        str(run / "callback-os-equation-before-usb.state"), "Y1"],
        cwd=ROOT, capture_output=True, text=True)
    (run / "callback-os-equation-before-usb.log").write_text(
        absent.stdout + absent.stderr, encoding="utf-8")
    if absent.returncode == 0 or 'Remote("NF")' not in absent.stderr:
        raise RuntimeError(f"expected initially empty Y1: {absent.stderr[-600:]}")

    evaluated = guest(run, "callback-equation-evaluated", flash,
                      run / "startup-progress-0.state",
                      "5 wait=300 1 sto alpha 1 1 enter wait=500", 1_200_000_000)
    ram = dump_state(evaluated, flash, RAM_START, RAM_END,
                     run / "callback-equation-ram.bin")

    def counter(at: int) -> int:
        return struct.unpack_from("<I", ram, at - RAM_START)[0]

    hits, failures = counter(hits_at), counter(failures_at)
    if (hits, failures) != (1, 0):
        raise RuntimeError(f"callback OS equation write: hits={hits}, failures={failures}")
    quit_state = guest(run, "callback-equation-quit", flash, evaluated,
                       "yequ wait=300", 350_000_000)
    slot = read_word(CLI, BUNDLE, flash, quit_state, 0x200A75E0)[0]
    allocation = read_word(CLI, BUNDLE, flash, quit_state, 0x2009B21C)[0]
    quit_path = read_word(CLI, BUNDLE, flash, quit_state, 0x2009C798)[0]
    if (slot, allocation, quit_path) != (0x00674390, 0, 0x71):
        raise RuntimeError("callback Quit did not restore SmartPad and release memory")
    output = run / "callback-os-equation-y1.cbor"
    exported = checked([
        str(ROOT / "target/release/export_os_equation.exe"), str(flash),
        str(quit_state), str(output),
        str(run / "callback-os-equation-usb.state"), "Y1"],
        run / "callback-os-equation-usb.log")
    resource = cbor2.loads(output.read_bytes())
    if (resource.get("metaData", {}).get("type") != 7 or
            resource["metaData"].get("flags") != 6 or
            resource.get("data") != bytes.fromhex("02e40000") or
            "guest resets=0" not in exported):
        raise RuntimeError(f"OS USB did not read back Y1=1: {resource!r}")

    grid = guest(run, "callback-equation-grid", flash, quit_state,
                 "on wait=300 yequ wait=500", 600_000_000)
    editor = guest(run, "callback-equation-editor", flash, grid,
                   "enter wait=300 yequ wait=500", 600_000_000)
    graph = guest(run, "callback-equation-graph", flash, editor,
                  "graph wait=500", 400_000_000)
    graph_file = run / "archive-xip-callback-equation-graph.png"
    pixels = Image.open(graph_file).convert("RGB")
    row_pixels = sum(1 for x in range(pixels.width)
                     if min(pixels.getpixel((x, 125))) < 235)
    if row_pixels < 300:
        raise RuntimeError(f"OS Graph did not draw Y1=1: row pixels={row_pixels}")
    screenshot_dir = ROOT / "docs/flowce/evidence"
    editor_file = run / "archive-xip-callback-equation-editor.png"
    shutil.copyfile(editor_file, screenshot_dir / "flowevo-callback-os-y1-editor.png")
    shutil.copyfile(graph_file, screenshot_dir / "flowevo-callback-os-y1-graph.png")
    report = {
        "firmware_version": "7.1.0.4421",
        "emulator_only": True,
        "physical_hardware_tested": False,
        "delivery": "guest XIP archive, SmartPad callback, keypad expression",
        "original_ui_action": "FlowEVO evaluates 1=>y1, then normal Quit",
        "native_write_hits": hits,
        "native_write_failures": failures,
        "smartpad_slot_after_quit": f"0x{slot:08x}",
        "os_usb_before": "NF",
        "os_usb_readback": resource["data"].hex(),
        "os_usb_flags": resource["metaData"]["flags"],
        "os_graph_expected_row_pixels": row_pixels,
        "editor_screenshot_sha256": hashlib.sha256(editor_file.read_bytes()).hexdigest(),
        "graph_screenshot_sha256": hashlib.sha256(graph_file.read_bytes()).hexdigest(),
        "guest_reset_count": 0,
    }
    (EVIDENCE / "flowevo-callback-os-equation-export.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"work_dir: {run}")


if __name__ == "__main__":
    main()
