"""Edit the upper bound in every FlowCE calculus form through SmartPad callbacks."""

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

from demo.flowce.audit_main_memory import dump_state
from demo.flowce.probe_main_session import parse_record
from demo.flowce.probe_main_session_archive import records as session_records
from demo.flowce.validate_xip_archive_session import guest
from demo.flowce.validate_xip_on_cancel import last_lines
from demo.flowce.validate_xip_on_irq import symbol

HOST_SHA256 = "9f4a0035e06a1b57a33105a6fb1ee83f9af5aa7c9cd44b9ba840748ffcdbc660"

# These exact/decimal values come from pinned FlowCE v2.4 hostgiac-phase0.
# The guest keys first fill the bound with 1 (3 for Average), then Del and 2.
CASES = (
    ("area", "enter", "xton enter enter 0 enter 1", "enter",
     "area(x,0,2)", "2", None, "1"),
    ("volume-discs", "right enter", "xton enter enter 0 enter 1",
     "enter enter", "volume(x,0,2,y=0)", "8*pi/3", "8.37758", "1"),
    ("volume-shells", "down enter", "xton enter enter 0 enter 1",
     "enter enter", "volume(x,0,2,x=0)", "16*pi/3", "16.7552", "1"),
    ("arclength", "down right enter", "xton enter 0 enter 1", "enter",
     "arclength(x,0,2)", "2*sqrt(2)", "2.82843", "1"),
    ("surfacearea", "down down enter", "xton enter 0 enter 1",
     "enter enter", "surfacearea(x,0,2,y=0)", "4*pi*sqrt(2)",
     "17.7715", "1"),
    ("average", "down down right enter", "xton square enter 0 enter 3",
     "enter", "average(x^(2),0,2)", "4/3", "1.33333", "3"),
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--only", choices=tuple(row[0] for row in CASES))
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    cards = json.loads((run / "callback-application-cards-summary.json").read_text())
    image = (run / "attempt-0.bin").read_bytes()
    image_sha = hashlib.sha256(image).hexdigest()
    if (not startup.get("callback_fiber_trial") or
            cards.get("native_image_sha256") != image_sha or
            not cards.get("all_cases_passed")):
        raise RuntimeError("requires the checked six-card callback image")
    work = run / "callback-application-bounds"
    work.mkdir(exist_ok=True)
    elf = run / "attempt-0.elf"
    archive = int(startup["archive_address"], 16)
    delta = (int(startup["actual_data_base"], 16) -
             int(startup["linked_data_base"], 16))
    form_values = symbol(elf, "_ZL6af_val") + delta
    upper_bound = form_values + 3 * 64  # AF_B in pinned focus_menu.cc.
    missing_calls = symbol(elf, "evo_diagnostic_missing_calls") + delta

    def read(state: Path, flash: Path, address: int, size: int, name: str) -> bytes:
        return dump_state(state, flash, address, address + size,
                          work / f"{name}.bin")

    def word(state: Path, flash: Path, address: int, name: str) -> int:
        return int.from_bytes(read(state, flash, address, 4, name), "little")

    results = {}
    for label, select, prefix, finish, expression, exact, decimal, old in CASES:
        if args.only and args.only != label:
            continue
        flash = work / f"{label}.flash"
        shutil.copyfile(run / "before-smartpad.flash", flash)
        state = guest(work, f"{label}-form", flash,
                      run / "startup-progress-0.state",
                      f"5 wait=300 window wait=300 0 wait=300 {select} wait=300",
                      900_000_000)
        before = word(state, flash, missing_calls, f"{label}-missing-before")
        filled = guest(work, f"{label}-filled", flash, state,
                       prefix + " wait=200", 700_000_000)
        old_field = read(filled, flash, upper_bound, 64,
                         f"{label}-bound-before").split(b"\0", 1)[0]
        if old_field != old.encode("ascii"):
            raise RuntimeError(f"{label}: initial upper bound is {old_field!r}")
        edited = guest(work, f"{label}-edited", flash, filled,
                       "del 2 wait=200", 300_000_000)
        new_field = read(edited, flash, upper_bound, 64,
                         f"{label}-bound-after").split(b"\0", 1)[0]
        if new_field != b"2":
            raise RuntimeError(f"{label}: edited upper bound is {new_field!r}")
        result = guest(work, f"{label}-result", flash, edited,
                       finish + " wait=500", 900_000_000)
        data = lambda name: symbol(elf, name) + delta
        lines = last_lines(work, result, flash, data, f"{label}-result")
        if lines != [expression, exact]:
            raise RuntimeError(f"{label}: expected {[expression, exact]!r}, got {lines!r}")
        result_screen = work / f"archive-xip-{label}-result.png"
        approximate = None
        if decimal:
            decimal_flash = work / f"{label}-decimal.flash"
            shutil.copyfile(flash, decimal_flash)
            decimal_state = guest(work, f"{label}-decimal", decimal_flash,
                                  result, "up wait=200 trace wait=300", 500_000_000)
            decimal_lines = last_lines(work, decimal_state, decimal_flash,
                                       data, f"{label}-decimal")
            if not decimal_lines or decimal_lines[-1] != decimal:
                raise RuntimeError(f"{label}: decimal form is {decimal_lines!r}")
            approximate = decimal_lines[-1]
        after = word(result, flash, missing_calls, f"{label}-missing-after")
        if before != after or flash.read_bytes()[
                archive + 16:archive + 16 + len(image)] != image:
            raise RuntimeError(f"{label}: placeholder call or changed XIP image")
        quit_state = guest(work, f"{label}-quit", flash, result,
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
        if saved[-2:] != [expression, exact]:
            raise RuntimeError(f"{label}: edited result not saved on Quit")
        results[label] = {
            "upper_bound_before_edit": old,
            "upper_bound_after_edit": new_field.decode("ascii"),
            "native_form_input": expression,
            "exact_result": exact,
            "decimal_result": approximate,
            "result_screen_sha256": hashlib.sha256(result_screen.read_bytes()).hexdigest(),
            "placeholder_service_calls_before": before,
            "placeholder_service_calls_after": after,
            "saved_result": saved[-1],
            "normal_quit_restored_smartpad": True,
            "archive_image_unchanged": True,
            "guest_resets": 0,
        }
        print(f"{label}: {exact}", flush=True)
    report = {
        "firmware_version": "7.1.0.4421",
        "emulator_only": True,
        "native_image_sha256": image_sha,
        "pinned_host_binary_sha256": HOST_SHA256,
        "upper_field_offset": 3 * 64,
        "cases": results,
        "all_cases_passed": len(results) == (1 if args.only else len(CASES)),
        "physical_hardware": "untested",
    }
    name = ("callback-application-bounds-summary.json" if not args.only else
            f"callback-application-bound-{args.only}-summary.json")
    (run / name).write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
