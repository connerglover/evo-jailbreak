"""Exercise missing-bound messages and recovery in all six callback forms."""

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
from demo.flowce.validate_callback_application_bounds import (
    CASES as BOUND_CASES, HOST_SHA256,
)
from demo.flowce.validate_xip_archive_session import guest
from demo.flowce.validate_xip_on_cancel import last_lines
from demo.flowce.validate_xip_on_irq import symbol


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--only", choices=tuple(row[0] for row in BOUND_CASES))
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    bounds = json.loads((run / "callback-application-bounds-summary.json").read_text())
    image = (run / "attempt-0.bin").read_bytes()
    image_sha = hashlib.sha256(image).hexdigest()
    if (not startup.get("callback_fiber_trial") or
            bounds.get("native_image_sha256") != image_sha or
            not bounds.get("all_cases_passed")):
        raise RuntimeError("requires six checked edited-bound callback results")
    work = run / "callback-application-errors"
    work.mkdir(exist_ok=True)
    elf = run / "attempt-0.elf"
    archive = int(startup["archive_address"], 16)
    delta = (int(startup["actual_data_base"], 16) -
             int(startup["linked_data_base"], 16))

    def data(name: str) -> int:
        return symbol(elf, name) + delta

    def read(state: Path, flash: Path, address: int, size: int, name: str) -> bytes:
        return dump_state(state, flash, address, address + size,
                          work / f"{name}.bin")

    def word(state: Path, flash: Path, address: int, name: str) -> int:
        return int.from_bytes(read(state, flash, address, 4, name), "little")

    results = {}
    for label, select, prefix, finish, expression, exact, _, _ in BOUND_CASES:
        if args.only and args.only != label:
            continue
        flash = work / f"{label}.flash"
        shutil.copyfile(run / "before-smartpad.flash", flash)
        form = guest(work, f"{label}-form", flash,
                     run / "startup-progress-0.state",
                     f"5 wait=300 window wait=300 0 wait=300 {select} wait=300",
                     900_000_000)
        before = word(form, flash, data("evo_diagnostic_missing_calls"),
                      f"{label}-missing-before")
        # BOUND_CASES fills the last field with 1 or 3. Leave it empty and
        # press Enter through the remaining fields to invoke af_call().
        without_upper = prefix.rsplit(" ", 1)[0]
        error = guest(work, f"{label}-error", flash, form,
                      without_upper + " " + finish + " wait=300",
                      900_000_000)
        expected_message = ("this one too, or neither" if label in (
            "area", "volume-discs", "volume-shells") else "fill this in first")
        pointer = word(error, flash, data("_ZL6af_err"), f"{label}-error-pointer")
        message = read(error, flash, pointer, 40,
                       f"{label}-error-text").split(b"\0", 1)[0].decode("ascii")
        selection = read(error, flash, data("_ZL6af_sel"), 1,
                         f"{label}-selection")[0]
        expected_selection = 3 if label in (
            "area", "volume-discs", "volume-shells") else 2
        upper = read(error, flash, data("_ZL6af_val") + 192, 64,
                     f"{label}-upper").split(b"\0", 1)[0]
        history_count = word(error, flash, data("Last_Line"),
                             f"{label}-history-before-recovery")
        if (message != expected_message or selection != expected_selection or
                upper or history_count != 0):
            raise RuntimeError(
                f"{label}: error {message!r}, field {selection}, "
                f"upper {upper!r}, history {history_count}")
        error_screen = work / f"archive-xip-{label}-error.png"
        recovered = guest(work, f"{label}-recovered", flash, error,
                          "2 " + finish + " wait=500", 900_000_000)
        lines = last_lines(work, recovered, flash, data, f"{label}-recovered")
        if lines != [expression, exact]:
            raise RuntimeError(f"{label}: recovery gave {lines!r}")
        after = word(recovered, flash, data("evo_diagnostic_missing_calls"),
                     f"{label}-missing-after")
        if before != after or flash.read_bytes()[
                archive + 16:archive + 16 + len(image)] != image:
            raise RuntimeError(f"{label}: placeholder call or changed XIP image")
        quit_state = guest(work, f"{label}-quit", flash, recovered,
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
            raise RuntimeError(f"{label}: recovery was not saved")
        results[label] = {
            "missing_upper_bound": True,
            "error_text": message,
            "selected_field": selection,
            "history_rows_before_recovery": history_count,
            "error_screen_sha256": hashlib.sha256(error_screen.read_bytes()).hexdigest(),
            "recovered_expression": expression,
            "recovered_answer": exact,
            "saved_answer": saved[-1],
            "placeholder_service_calls_before": before,
            "placeholder_service_calls_after": after,
            "normal_quit_restored_smartpad": True,
            "archive_image_unchanged": True,
            "guest_resets": 0,
        }
        print(f"{label}: {message} -> {exact}", flush=True)
    report = {
        "firmware_version": "7.1.0.4421",
        "emulator_only": True,
        "native_image_sha256": image_sha,
        "pinned_host_binary_sha256": HOST_SHA256,
        "cases": results,
        "all_cases_passed": len(results) == (1 if args.only else len(BOUND_CASES)),
        "physical_hardware": "untested",
    }
    name = ("callback-application-errors-summary.json" if not args.only else
            f"callback-application-error-{args.only}-summary.json")
    (run / name).write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
