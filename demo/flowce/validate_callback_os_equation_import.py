"""Import an Evo OS Y equation through FlowEVO's full SmartPad callback."""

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
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state
from demo.flowce.validate_os_equation_import import CASES
from demo.flowce.validate_xip_archive_session import checked, guest
from demo.flowce.validate_xip_on_irq import symbol
from tools.validate_launcher_hook import read_word

RAM_START, RAM_END = 0x200f0000, 0x20145000
EVIDENCE = ROOT / "demo/flowce/evidence"
SENDER = ROOT / "target/release/send_os_equation.exe"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path,
                        help="evidence_dir from probe_phase3_guest.py --main-fiber")
    parser.add_argument("--case", choices=CASES, default="polynomial")
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    callback = json.loads((run / "callback-fiber-summary.json").read_text())
    if not all(startup.get(key) for key in (
            "callback_fiber_trial", "owned_pic_data_trial", "owned_work_trial",
            "xip_reloc_trial", "xip_scan_trial", "main1_traced")) or not (
            callback.get("callback_calculation_passed") and
            callback.get("quit_released_category0_allocation")):
        raise RuntimeError("requires a lifecycle-validated full callback image")
    image = (run / "attempt-0.bin").read_bytes()
    if callback.get("image_sha256") != hashlib.sha256(image).hexdigest():
        raise RuntimeError("callback lifecycle summary belongs to another image")
    label = f"callback-os-equation-import-{args.case}"
    resource_name, expression = CASES[args.case]
    slot = 2 if args.case == "y2" else 9 if args.case == "y9" else 1
    flash = run / f"{label}.flash"
    shutil.copyfile(run / "before-smartpad.flash", flash)
    checked(["cargo", "build", "--release", "--bin", "send_os_equation"],
            run / f"{label}-build.log")
    sent = run / f"{label}-sent.state"
    transfer = checked([
        str(SENDER), str(flash), str(EVIDENCE / resource_name),
        str(sent), "0", str(run / "home.state")],
        run / f"{label}-send.log")
    if "guest resets=0" not in transfer:
        raise RuntimeError("OS Y transfer reset the guest")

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
    pre_import_flash = run / f"{label}-before-import.flash"
    shutil.copyfile(flash, pre_import_flash)
    imported = guest(run, f"{label}-imported", flash, prompt,
                     f"{slot} wait=500", 650_000_000)

    elf = run / "attempt-0.elf"
    archive = int(startup["archive_address"], 16)
    linked_code = int(startup["linked_address"], 16)
    native_read = symbol(elf, "evo_os_equation_read") + archive - linked_code
    trace = checked([
        str(CLI), "run", str(BUNDLE), "--flash-file", str(pre_import_flash),
        "--load-state", str(prompt), "--keys", f"{slot} wait=500",
        "--max-cycles", "650000000", "--trace-range",
        f"{native_read:08x}..{native_read + 4:08x}"],
        run / f"{label}-native-trace.log")
    if f"N {native_read:08x}:" not in trace:
        raise RuntimeError("guest did not fetch native OS Y reader instructions")
    delta = (int(startup["actual_data_base"], 16) -
             int(startup["linked_data_base"], 16))

    def data(name: str) -> int:
        return symbol(elf, name) + delta

    def word(raw: bytes, at: int) -> int:
        return struct.unpack_from("<I", raw, at - RAM_START)[0]

    ram = dump_state(imported, flash, RAM_START, RAM_END,
                     run / f"{label}-imported-ram.bin")
    reads = word(ram, data("evo_os_equation_read_hits"))
    unsupported = word(ram, data("evo_os_equation_unsupported_tokens"))
    edit_pointer = word(ram, data("_ZL9Edit_Line"))
    if not RAM_START <= edit_pointer < RAM_END - 100:
        raise RuntimeError("imported editor pointer outside owned RAM")
    edit_text = ram[edit_pointer - RAM_START:edit_pointer - RAM_START + 100]
    edit_text = edit_text.split(b"\0", 1)[0].decode("latin1")
    if (reads, unsupported, edit_text) != (1, 0, f"{expression}=>y{slot}"):
        raise RuntimeError(f"callback OS import differed: reads={reads}, "
                           f"unsupported={unsupported}, edit={edit_text!r}")

    evaluated = guest(run, f"{label}-evaluated", flash, imported,
                      "enter wait=500", 650_000_000)
    evaluated_ram = dump_state(evaluated, flash, RAM_START, RAM_END,
                               run / f"{label}-evaluated-ram.bin")
    count = word(evaluated_ram, data("Last_Line"))
    line_base = word(evaluated_ram, data("Line"))
    if not 2 <= count <= 100 or not RAM_START <= line_base < RAM_END - count * 16:
        raise RuntimeError(f"invalid evaluated history: count={count}, base={line_base:#x}")
    lines = []
    for index in range(count):
        pointer = word(evaluated_ram, line_base + 16 * index)
        if not RAM_START <= pointer < RAM_END - 100:
            raise RuntimeError("history pointer outside owned RAM")
        line = evaluated_ram[pointer - RAM_START:pointer - RAM_START + 100]
        lines.append(line.split(b"\0", 1)[0].decode("latin1"))
    expected_result = "ln(x)/ln(10)" if args.case == "log" else expression
    if lines[-2:] != [f"{expression}=>y{slot}", expected_result]:
        raise RuntimeError(f"callback imported equation did not evaluate: {lines}")

    quit_state = guest(run, f"{label}-quit", flash, evaluated,
                       "yequ wait=300", 350_000_000)
    slot_pointer = read_word(CLI, BUNDLE, flash, quit_state, 0x200A75E0)[0]
    allocation = read_word(CLI, BUNDLE, flash, quit_state, 0x2009B21C)[0]
    quit_path = read_word(CLI, BUNDLE, flash, quit_state, 0x2009C798)[0]
    if (slot_pointer, allocation, quit_path) != (0x00674390, 0, 0x71):
        raise RuntimeError("callback equation Quit did not restore SmartPad")
    if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
        raise RuntimeError("OS equation import changed the native XIP image")

    report = {
        "firmware_version": "7.1.0.4421",
        "emulator_only": True,
        "physical_hardware_tested": False,
        "case": args.case,
        "source": f"Evo OS Y{slot} through guest USB",
        "path": "SmartPad callback -> FlowEVO File menu -> OS lookup -> Giac",
        "os_lookup_address": "0x004578e0",
        "native_reader_address": f"0x{native_read:08x}",
        "native_reader_traced": True,
        "native_read_hits": reads,
        "unsupported_tokens": unsupported,
        "imported_edit_text": edit_text,
        "evaluated_history_tail": lines[-2:],
        "normal_quit_restored_smartpad": True,
        "guest_reset_count": 0,
        "import_screenshot_sha256": hashlib.sha256(
            (run / f"archive-xip-{label}-imported.png").read_bytes()).hexdigest(),
        "evaluate_screenshot_sha256": hashlib.sha256(
            (run / f"archive-xip-{label}-evaluated.png").read_bytes()).hexdigest(),
    }
    if args.case == "polynomial":
        screenshots = ROOT / "docs/flowce/evidence"
        shutil.copyfile(run / f"archive-xip-{label}-imported.png",
                        screenshots / "flowevo-callback-os-y1-imported.png")
        shutil.copyfile(run / f"archive-xip-{label}-evaluated.png",
                        screenshots / "flowevo-callback-os-y1-evaluated.png")
        shutil.copyfile(run / f"{label}-native-trace.log",
                        EVIDENCE / "flowevo-callback-os-equation-import-native-trace.log")
    (EVIDENCE / f"flowevo-callback-os-equation-import-{args.case}.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"work_dir: {run}")


if __name__ == "__main__":
    main()
