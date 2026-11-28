"""Import an Evo OS Y1 through FlowEVO's original File menu and evaluate it."""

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

from demo.flowce.audit_main_memory import ROOT, dump_state
from demo.flowce.validate_xip_archive_session import checked, guest

SENDER = ROOT / "target/release/send_os_equation.exe"
RAM_START, RAM_END = 0x200f0000, 0x20145000
CASES = {
    "polynomial": ("flowevo-os-equation-y1.cbor", "x^2+1"),
    "sin": ("flowevo-os-equation-sin.cbor", "sin(x)"),
    "asin": ("flowevo-os-equation-asin.cbor", "asin(x)"),
    "cos": ("flowevo-os-equation-cos.cbor", "cos(x)"),
    "acos": ("flowevo-os-equation-acos.cbor", "acos(x)"),
    "tan": ("flowevo-os-equation-tan.cbor", "tan(x)"),
    "atan": ("flowevo-os-equation-atan.cbor", "atan(x)"),
    "ln": ("flowevo-os-equation-ln.cbor", "ln(x)"),
    "sqrt": ("flowevo-os-equation-sqrt.cbor", "sqrt(2)"),
    "negative-sqrt": ("flowevo-os-equation-negative-sqrt.cbor", "-sqrt(2)"),
    "fraction": ("flowevo-os-equation-fraction.cbor", "1/2"),
    "pi": ("flowevo-os-equation-pi.cbor", "pi"),
    "exp": ("flowevo-os-equation-exp.cbor", "exp(x)"),
    "log": ("flowevo-os-equation-log.cbor", "log10((x))"),
    "y2": ("flowevo-os-equation-y2.cbor", "2"),
    "y9": ("flowevo-os-equation-y9.cbor", "9"),
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    parser.add_argument("--case", choices=CASES, default="polynomial")
    parser.add_argument("--replace-from", choices=CASES,
                        help="send this equation first, then replace it with --case")
    args = parser.parse_args()
    run = args.run_dir.resolve()
    resource_name, expression = CASES[args.case]
    resource_path = ROOT / "demo/flowce/evidence" / resource_name
    slot = 2 if args.case == "y2" else 9 if args.case == "y9" else 1
    label = (f"os-equation-replace-{args.replace_from}-to-{args.case}"
             if args.replace_from else f"os-equation-{args.case}")
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("xip_scan_trial") and startup.get("owned_work_trial") and
            startup.get("direct_poll")):
        raise RuntimeError("requires the OS-owned XIP direct-keypad trial")
    flash = run / f"{label}.flash"
    shutil.copyfile(run / "before-smartpad.flash", flash)
    checked(["cargo", "build", "--release", "--bin", "send_os_equation",
             *(["--bin", "probe_os_equation_lookup"] if args.replace_from else [])],
            run / f"{label}-build.log")
    previous = run / "home.state"
    if args.replace_from:
        if args.replace_from != "polynomial" or args.case != "sin":
            raise RuntimeError("replacement trial currently checks polynomial Y1 -> sin Y1")
        first = run / f"{label}-first.state"
        first_resource = ROOT / "demo/flowce/evidence" / CASES[args.replace_from][0]
        first_send = checked([str(SENDER), str(flash), str(first_resource),
                              str(first), "0", str(previous)],
                             run / f"{label}-first-send.log")
        if "guest resets=0" not in first_send:
            raise RuntimeError("first Y1 transfer reset guest")
        lookup = ROOT / "target/release/probe_os_equation_lookup.exe"
        initial = checked([str(lookup), str(flash), str(first)],
                          run / f"{label}-first-lookup.log")
        if "tokens=6 guest resets=0" not in initial:
            raise RuntimeError("first Y1 did not reach OS lookup")
        previous = first
    sent = run / f"{label}-sent.state"
    final_send = checked([str(SENDER), str(flash), str(resource_path), str(sent),
                          "0", str(previous)], run / f"{label}-send.log")
    if "guest resets=0" not in final_send:
        raise RuntimeError("final Y-equation transfer reset guest")
    launcher = guest(run, f"{label}-launcher", flash, sent,
                     "on wait=500", 300_000_000)
    splash = guest(run, f"{label}-splash", flash, launcher,
                   "down down down right right enter wait=300", 600_000_000)
    console = guest(run, f"{label}-console", flash, splash,
                    "5 wait=300", 600_000_000)
    file_menu = guest(run, f"{label}-file-menu", flash, console,
                      "graph " + "down " * 6 + "enter wait=300", 650_000_000)
    prompt = guest(run, f"{label}-prompt", flash, file_menu,
                   "down " * 7 + "enter wait=300", 750_000_000)
    imported = guest(run, f"{label}-imported", flash, prompt,
                     f"{slot} wait=500", 650_000_000)
    imported_flash = run / f"{label}-imported.flash"
    shutil.copyfile(flash, imported_flash)

    nm = subprocess.run(["arm-none-eabi-nm", str(run / "attempt-0.elf")],
                        cwd=ROOT, check=True, capture_output=True, text=True).stdout
    linked_base = int(startup["linked_data_base"], 16)
    actual_base = int(startup["actual_data_base"], 16)

    def address(name: str) -> int:
        match = re.search(rf"^([0-9a-f]+) [A-Za-z] {re.escape(name)}$", nm, re.M)
        if not match:
            raise RuntimeError(f"OS equation adapter absent from native image: {name}")
        return actual_base + int(match[1], 16) - linked_base

    ram = dump_state(imported, imported_flash, RAM_START, RAM_END,
                     run / f"{label}-imported-ram.bin")

    def word(raw: bytes, at: int) -> int:
        return struct.unpack_from("<I", raw, at - RAM_START)[0]

    reads = word(ram, address("evo_os_equation_read_hits"))
    unsupported = word(ram, address("evo_os_equation_unsupported_tokens"))
    edit_pointer = word(ram, address("_ZL9Edit_Line"))
    if not RAM_START <= edit_pointer < RAM_END - 100:
        raise RuntimeError("imported editor pointer outside owned RAM")
    edit_text = ram[edit_pointer - RAM_START:edit_pointer - RAM_START + 100]
    edit_text = edit_text.split(b"\0", 1)[0].decode("latin1")
    if reads != 1 or unsupported != 0 or edit_text != f"{expression}=>y{slot}":
        raise RuntimeError(f"OS Y1 did not reach editor: reads={reads} "
                           f"unsupported={unsupported} edit={edit_text!r}")

    evaluated = guest(run, f"{label}-evaluated", flash, imported,
                      "enter wait=500", 650_000_000)
    evaluated_ram = dump_state(evaluated, flash, RAM_START, RAM_END,
                               run / f"{label}-evaluated-ram.bin")
    count = word(evaluated_ram, address("Last_Line"))
    line_base = word(evaluated_ram, address("Line"))
    if not 2 <= count <= 100 or not RAM_START <= line_base < RAM_END - count * 16:
        raise RuntimeError(f"invalid evaluated history: count={count} base={line_base:#x}")
    lines = []
    for index in range(count):
        pointer = word(evaluated_ram, line_base + 16 * index)
        if not RAM_START <= pointer < RAM_END - 100:
            raise RuntimeError("history pointer outside owned RAM")
        line = evaluated_ram[pointer - RAM_START:pointer - RAM_START + 100]
        lines.append(line.split(b"\0", 1)[0].decode("latin1"))
    result = "ln(x)/ln(10)" if args.case == "log" else expression
    if lines[-2:] != [f"{expression}=>y{slot}", result]:
        raise RuntimeError(f"imported equation did not evaluate as expected: {lines}")

    report = {
        "diagnostic_only": True,
        "firmware_version": "7.1.0.4421",
        "emulator_only": True,
        "physical_hardware_tested": False,
        "source": f"Evo OS Y{slot} imported through guest USB into RAM",
        "case": args.case,
        "replaced_from": args.replace_from,
        "initial_lookup_verified": bool(args.replace_from),
        "path": "FlowEVO original File menu -> OS lookup -> token bridge -> Giac",
        "os_lookup_address": "0x004578e0",
        "native_read_hits": reads,
        "unsupported_tokens": unsupported,
        "imported_edit_text": edit_text,
        "evaluated_history_tail": lines[-2:],
        "guest_reset_count": 0,
        "import_screenshot_sha256": hashlib.sha256(
            (run / f"archive-xip-{label}-imported.png").read_bytes()).hexdigest(),
        "evaluate_screenshot_sha256": hashlib.sha256(
            (run / f"archive-xip-{label}-evaluated.png").read_bytes()).hexdigest(),
    }
    (run / f"{label}-summary.json").write_text(
        json.dumps(report, indent=2) + "\n")
    suffix = (f"-replace-{args.replace_from}-to-{args.case}"
              if args.replace_from else "" if args.case == "polynomial"
              else f"-{args.case}")
    retained = ROOT / f"demo/flowce/evidence/flowevo-os-equation-import{suffix}.json"
    retained.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
