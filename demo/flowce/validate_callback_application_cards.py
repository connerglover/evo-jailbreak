"""Replay all six original FlowCE Applications cards through SmartPad callbacks."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys

if sys.path and Path(sys.path[0]).resolve() == Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from demo.flowce.audit_main_memory import BUNDLE, CLI, dump_state
from demo.flowce.probe_main_session import parse_record
from demo.flowce.probe_main_session_archive import records as session_records
from demo.flowce.validate_xip_application_cards import CASES as OTHER_CARDS
from demo.flowce.validate_xip_archive_session import checked, guest
from demo.flowce.validate_xip_on_cancel import last_lines
from demo.flowce.validate_xip_on_irq import symbol

CASES = (
    ("area", "enter", "xton enter enter 0 enter 1 enter", "area(x,0,1)", "1/2", "0.5"),
    *OTHER_CARDS,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--only", choices=tuple(row[0] for row in CASES))
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    callback = json.loads((run / "callback-fiber-summary.json").read_text())
    if not (startup.get("callback_fiber_trial") and
            startup.get("xip_scan_trial") and
            callback.get("callback_f1_factor_saved_on_quit")):
        raise RuntimeError("requires a validated owned callback image")
    elf = run / "attempt-0.elf"
    image = (run / "attempt-0.bin").read_bytes()
    archive = int(startup["archive_address"], 16)
    delta = (int(startup["actual_data_base"], 16) -
             int(startup["linked_data_base"], 16))
    work = run / "callback-application-cards"
    work.mkdir(exist_ok=True)

    def data(name: str) -> int:
        return symbol(elf, name) + delta

    def read(state: Path, flash: Path, address: int, size: int, label: str) -> bytes:
        return dump_state(state, flash, address, address + size,
                          work / f"{label}.bin")

    def word(state: Path, flash: Path, address: int, label: str) -> int:
        return int.from_bytes(read(state, flash, address, 4, label), "little")

    results = {}
    for label, select, keys, expression, exact, decimal in CASES:
        if args.only and args.only != label:
            continue
        flash = work / f"{label}.flash"
        shutil.copyfile(run / "before-smartpad.flash", flash)
        state = guest(work, f"{label}-form", flash,
                      run / "startup-progress-0.state",
                      f"5 wait=300 window wait=300 0 wait=300 {select} wait=300",
                      900_000_000)
        if label == "area":
            trace_flash = work / "area-trace.flash"
            shutil.copyfile(flash, trace_flash)
        before = word(state, flash, data("evo_diagnostic_missing_calls"),
                      f"{label}-missing-before")
        state = guest(work, f"{label}-result", flash, state,
                      keys + " wait=500", 900_000_000)
        shutil.copyfile(flash, work / f"{label}-result.flash")
        lines = last_lines(work, state, flash, data, f"{label}-result")
        if lines != [expression, exact]:
            raise RuntimeError(f"{label}: expected {[expression, exact]!r}, got {lines!r}")
        field = read(state, flash, data("_ZL6af_val"), 64,
                     f"{label}-first-field").split(b"\0", 1)[0]
        if not field.startswith(b"x"):
            raise RuntimeError(f"{label}: first field is {field!r}")
        after = word(state, flash, data("evo_diagnostic_missing_calls"),
                     f"{label}-missing-after")
        if before != after:
            raise RuntimeError(f"{label}: called a placeholder Evo service")
        if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
            raise RuntimeError(f"{label}: modified the XIP image")
        screenshot = work / f"archive-xip-{label}-result.png"
        approximate = None
        if decimal:
            decimal_flash = work / f"{label}-decimal.flash"
            shutil.copyfile(flash, decimal_flash)
            decimal_state = guest(work, f"{label}-decimal", decimal_flash,
                                  state, "up wait=200 trace wait=300", 500_000_000)
            decimal_lines = last_lines(work, decimal_state, decimal_flash,
                                       data, f"{label}-decimal")
            if not decimal_lines or decimal_lines[-1] != decimal:
                raise RuntimeError(f"{label}: decimal form is {decimal_lines!r}")
            approximate = decimal_lines[-1]
        if label == "area":
            newline = symbol(elf, "_Z15Console_NewLineii") + int(
                startup["flash_delta"])
            trace = checked([str(CLI), "run", str(BUNDLE), "--flash-file",
                             str(trace_flash), "--load-state", str(
                                 work / "archive-xip-area-form.state"),
                             "--keys", keys + " wait=500", "--max-cycles",
                             "900000000", "--trace-range",
                             f"{newline:08x}..{newline + 4:08x}"],
                            work / "area-native-trace.log")
            if f"N {newline:08x}:" not in trace:
                raise RuntimeError("original native Console_NewLine not traced")
        active = word(state, flash, 0x2009b21c, f"{label}-active-pointer")
        if not active:
            raise RuntimeError(f"{label}: missing live OS allocation")
        quit_state = guest(work, f"{label}-quit", flash, state,
                           "yequ wait=300", 300_000_000)
        if (word(quit_state, flash, 0x2009c798, f"{label}-quit-marker") != 0x71 or
                word(quit_state, flash, 0x200a75e0, f"{label}-slot") !=
                0x00674390 or
                word(quit_state, flash, 0x2009b21c, f"{label}-released") != 0):
            raise RuntimeError(f"{label}: Quit did not restore SmartPad")
        sessions = session_records(flash.read_bytes())
        saved = ([row["text"] for row in parse_record(
            max(sessions, key=lambda item: item["generation"])["bytes"])["rows"]]
                 if sessions else [])
        if not saved or saved[-2:] != [expression, exact]:
            raise RuntimeError(f"{label}: answer not saved on Quit: {saved[-2:]}")
        results[label] = {
            "native_form_input": expression,
            "native_first_field": field.decode("ascii"),
            "exact_result": exact,
            "decimal_result": approximate,
            "exact_screen_sha256": hashlib.sha256(screenshot.read_bytes()).hexdigest(),
            "saved_result": saved[-1],
            "native_console_newline_traced": label == "area",
            "placeholder_service_calls_before": before,
            "placeholder_service_calls_after": after,
            "archive_image_unchanged": True,
            "os_allocation_released": True,
            "normal_quit_restored_smartpad": True,
            "guest_resets": 0,
        }
        print(f"{label}: {exact}", flush=True)
    report = {
        "firmware_version": "7.1.0.4421",
        "emulator_only": True,
        "native_image_sha256": hashlib.sha256(image).hexdigest(),
        "cases": results,
        "all_cases_passed": len(results) == (1 if args.only else len(CASES)),
        "physical_hardware": "untested",
    }
    name = ("callback-application-cards-summary.json" if not args.only else
            f"callback-application-card-{args.only}-summary.json")
    (run / name).write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
