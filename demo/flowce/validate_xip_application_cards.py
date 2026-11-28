"""Replay the remaining FlowCE calculus application cards in the Evo guest."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from PIL import Image

from demo.flowce.audit_main_memory import dump_state
from demo.flowce.validate_flowevo_hardware_launcher import SMARTPAD_SHA256
from demo.flowce.validate_xip_archive_session import guest
from demo.flowce.validate_xip_on_cancel import last_lines
from demo.flowce.validate_xip_on_irq import symbol

CASES = (
    ("volume-discs", "right enter", "xton enter enter 0 enter 1 enter enter",
     "volume(x,0,1,y=0)", "pi/3", "1.0472"),
    ("volume-shells", "down enter", "xton enter enter 0 enter 1 enter enter",
     "volume(x,0,1,x=0)", "2*pi/3", "2.0944"),
    ("arclength", "down right enter", "xton enter 0 enter 1 enter",
     "arclength(x,0,1)", "sqrt(2)", "1.41421"),
    ("surfacearea", "down down enter", "xton enter 0 enter 1 enter enter",
     "surfacearea(x,0,1,y=0)", "pi*sqrt(2)", "4.44288"),
    ("average", "down down right enter", "xton square enter 0 enter 3 enter",
     "average(x^(2),0,3)", "3", None),
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    parser.add_argument("--only", choices=tuple(case[0] for case in CASES))
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("direct_poll") and startup.get("xip_scan_trial") and
            startup.get("owned_work_trial") and startup.get("xip_reloc_trial") and
            startup["heap_bytes"] >= 200000):
        raise RuntimeError("requires the OS-owned XIP direct-keypad guest run")
    elf = run / "attempt-0.elf"
    linked_data = int(startup["linked_data_base"], 16)
    actual_data = int(startup["actual_data_base"], 16)
    archive = int(startup["archive_address"], 16)
    image = (run / "attempt-0.bin").read_bytes()

    def data(name: str) -> int:
        return actual_data + symbol(elf, name) - linked_data

    def read(state: pathlib.Path, flash: pathlib.Path, address: int,
             size: int, label: str) -> bytes:
        return dump_state(state, flash, address, address + size,
                          run / f"app-cards-{label}.bin")

    def word(state: pathlib.Path, flash: pathlib.Path, address: int,
             label: str) -> int:
        return int.from_bytes(read(state, flash, address, 4, label), "little")

    cases = [case for case in CASES if not args.only or case[0] == args.only]
    results = {}
    final = None
    for label, select, enter, expression, exact, decimal in cases:
        flash = run / f"app-cards-{label}.flash"
        shutil.copyfile(run / "main-direct-third.flash", flash)
        state = run / "main-direct-third.state"
        state = guest(run, f"app-cards-{label}-calculus", flash, state,
                      "window wait=300", 300_000_000)
        state = guest(run, f"app-cards-{label}-applications", flash, state,
                      "0 wait=300", 350_000_000)
        state = guest(run, f"app-cards-{label}-form", flash, state,
                      select + " wait=300", 450_000_000)
        before = word(state, flash, data("evo_diagnostic_missing_calls"),
                      f"{label}-missing-before")
        state = guest(run, f"app-cards-{label}-result", flash, state,
                      enter + " wait=500", 900_000_000)
        result_flash = run / f"app-cards-{label}-result.flash"
        shutil.copyfile(flash, result_flash)
        lines = last_lines(run, state, flash, data, f"app-cards-{label}-result")
        if lines != [expression, exact]:
            raise RuntimeError(f"{label}: expected {[expression, exact]!r}, got {lines!r}")
        field = read(state, flash, data("_ZL6af_val"), 64,
                     f"{label}-first-field").split(b"\0", 1)[0]
        if not field.startswith(b"x"):
            raise RuntimeError(f"{label}: first field is {field!r}")
        approximate = None
        if decimal:
            decimal_flash = run / f"app-cards-{label}-decimal.flash"
            shutil.copyfile(flash, decimal_flash)
            decimal_state = guest(run, f"app-cards-{label}-decimal", decimal_flash,
                                  state, "up wait=200 trace wait=300", 500_000_000)
            decimal_lines = last_lines(run, decimal_state, decimal_flash, data,
                                       f"app-cards-{label}-decimal")
            if not decimal_lines or decimal_lines[-1] != decimal:
                raise RuntimeError(f"{label}: decimal form is {decimal_lines!r}")
            approximate = decimal_lines[-1]
        after = word(state, flash, data("evo_diagnostic_missing_calls"),
                     f"{label}-missing-after")
        if before != after:
            raise RuntimeError(f"{label}: called a placeholder Evo service")
        if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
            raise RuntimeError(f"{label}: changed the Archive image")
        results[label] = {
            "native_form_input": expression,
            "native_first_field": field.decode("ascii"),
            "exact_result": lines[-1],
            "decimal_result": approximate,
            "exact_screen_sha256": hashlib.sha256(
                (run / f"archive-xip-app-cards-{label}-result.png").read_bytes()).hexdigest(),
            "guest_reset_count": 0,
        }
        final = (state, result_flash)
    assert final is not None
    state, flash = final
    active = (word(state, flash, 0x2009b21c, "active-pointer"),
              word(state, flash, 0x2009b24c, "active-refcount"))
    quit_state = guest(run, "app-cards-quit", flash, state,
                       "+r1c5 +r1c4 wait=150 -r1c4 -r1c5", 350_000_000)
    released = (word(quit_state, flash, 0x2009b21c, "released-pointer"),
                word(quit_state, flash, 0x2009b24c, "released-refcount"))
    marker = word(quit_state, flash, 0x2009c7bc, "quit-marker")
    if active[0] == 0 or released != (0, active[1] - 1) or marker != 0x52535452:
        raise RuntimeError(f"normal Quit failed: {active} -> {released}, {marker:#x}")
    home = guest(run, "app-cards-home", flash, quit_state, "r1c4", 200_000_000)
    reopened = guest(run, "app-cards-reopen", flash, home,
                     "down down down right right enter wait=300", 350_000_000)
    slot = word(reopened, flash, 0x200a75e0, "reopened-slot")
    with Image.open(run / "archive-xip-app-cards-reopen.png") as screen:
        pixels = hashlib.sha256(screen.convert("RGB").tobytes()).hexdigest()
    if slot != 0x00674390 or pixels != SMARTPAD_SHA256:
        raise RuntimeError("usual SmartPad did not reopen")
    report = {
        "firmware_version": "7.1.0.4421",
        "diagnostic_only": True,
        "physical_hardware_tested": False,
        "image_sha256": hashlib.sha256(image).hexdigest(),
        "guest_route": "Evo keypad -> original FlowCE F2 Applications cards",
        "cases": results,
        "normal_quit_released_os_allocation": True,
        "usual_smartpad_restored": True,
    }
    name = "app-cards-summary.json" if not args.only else f"app-cards-{args.only}-summary.json"
    (run / name).write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
