"""Replay FlowCE's original Area form using Evo guest keypad events."""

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

from demo.flowce.audit_main_memory import BUNDLE, CLI, dump_state
from demo.flowce.validate_flowevo_hardware_launcher import SMARTPAD_SHA256
from demo.flowce.validate_xip_archive_session import checked, guest
from demo.flowce.validate_xip_on_cancel import last_lines
from demo.flowce.validate_xip_on_irq import symbol


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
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

    def data(name: str) -> int:
        return actual_data + symbol(elf, name) - linked_data

    def word(state: pathlib.Path, flash: pathlib.Path, address: int,
             label: str) -> int:
        raw = dump_state(state, flash, address, address + 4,
                         run / f"app-form-{label}.bin")
        return int.from_bytes(raw, "little")

    flash = run / "app-form.flash"
    shutil.copyfile(run / "main-direct-third.flash", flash)
    state = run / "main-direct-third.state"
    for label, keys, cycles in (
        ("calculus-menu", "window wait=300", 300_000_000),
        ("applications", "0 wait=300", 350_000_000),
        ("area-form", "enter wait=300", 400_000_000),
        ("x-field", "xton enter wait=300", 450_000_000),
    ):
        state = guest(run, f"app-form-{label}", flash, state, keys, cycles)
    raw_field = dump_state(state, flash, data("_ZL6af_val"),
                           data("_ZL6af_val") + 64,
                           run / "app-form-x-field.bin")
    first_field = raw_field.split(b"\0", 1)[0]
    if first_field != b"x":
        raise RuntimeError(f"X/T/theta key entered {first_field!r}, expected b'x'")
    missing_before = word(state, flash, data("evo_diagnostic_missing_calls"),
                          "missing-before")
    trace_flash = run / "app-form-trace.flash"
    shutil.copyfile(flash, trace_flash)
    result = guest(run, "app-form-result", flash, state,
                   "enter 0 enter 1 enter wait=500", 800_000_000)
    shutil.copyfile(flash, run / "app-form-result.flash")
    lines = last_lines(run, result, flash, data, "app-form-result")
    if lines != ["area(x,0,1)", "1/2"]:
        raise RuntimeError(f"Area form produced {lines!r}")
    native_newline = symbol(elf, "_Z15Console_NewLineii") + int(startup["flash_delta"])
    trace = checked([str(CLI), "run", str(BUNDLE), "--flash-file",
                     str(trace_flash), "--load-state", str(state), "--keys",
                     "enter 0 enter 1 enter wait=500", "--max-cycles", "800000000",
                     "--trace-range", f"{native_newline:08x}..{native_newline + 4:08x}"],
                    run / "app-form-native-trace.log")
    if f"N {native_newline:08x}:" not in trace:
        raise RuntimeError("native Console_NewLine did not run from the Area form")
    missing_after = word(result, flash, data("evo_diagnostic_missing_calls"),
                         "missing-after")
    if missing_after != missing_before:
        raise RuntimeError("Area form called a placeholder Evo service")
    image = (run / "attempt-0.bin").read_bytes()
    archive = int(startup["archive_address"], 16)
    if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
        raise RuntimeError("Area form changed the Archive image")
    form_flash = run / "app-form-decimal.flash"
    shutil.copyfile(flash, form_flash)
    decimal = guest(run, "app-form-decimal", form_flash, result,
                    "up wait=200 trace wait=300", 500_000_000)
    decimal_lines = last_lines(run, decimal, form_flash, data,
                               "app-form-decimal")
    if not decimal_lines or decimal_lines[-1] != "0.5":
        raise RuntimeError(f"Area decimal form produced {decimal_lines!r}")
    active = (word(result, flash, 0x2009b21c, "active-pointer"),
              word(result, flash, 0x2009b24c, "active-refcount"))
    quit_state = guest(run, "app-form-quit", flash, result,
                       "+r1c5 +r1c4 wait=150 -r1c4 -r1c5", 350_000_000)
    released = (word(quit_state, flash, 0x2009b21c, "released-pointer"),
                word(quit_state, flash, 0x2009b24c, "released-refcount"))
    marker = word(quit_state, flash, 0x2009c7bc, "quit-marker")
    if active[0] == 0 or released != (0, active[1] - 1) or marker != 0x52535452:
        raise RuntimeError(f"normal Quit failed: {active} -> {released}, {marker:#x}")
    home = guest(run, "app-form-home", flash, quit_state,
                 "r1c4", 200_000_000)
    reopened = guest(run, "app-form-reopen", flash, home,
                     "down down down right right enter wait=300", 350_000_000)
    slot = word(reopened, flash, 0x200a75e0, "reopened-slot")
    with Image.open(run / "archive-xip-app-form-reopen.png") as screen:
        pixels = hashlib.sha256(screen.convert("RGB").tobytes()).hexdigest()
    if slot != 0x00674390 or pixels != SMARTPAD_SHA256:
        raise RuntimeError("usual SmartPad did not reopen")
    report = {
        "firmware_version": "7.1.0.4421",
        "diagnostic_only": True,
        "physical_hardware_tested": False,
        "guest_route": "Evo keypad -> FlowCE F2 Applications -> Area form",
        "image_sha256": hashlib.sha256(image).hexdigest(),
        "x_key_field_bytes": first_field.decode("ascii"),
        "native_console_newline_address": f"0x{native_newline:08x}",
        "native_console_newline_traced": True,
        "placeholder_calls": missing_after,
        "archive_image_unchanged": True,
        "exact_console": lines,
        "decimal_console": decimal_lines,
        "exact_screen_sha256": hashlib.sha256((run / "archive-xip-app-form-result.png").read_bytes()).hexdigest(),
        "decimal_screen_sha256": hashlib.sha256((run / "archive-xip-app-form-decimal.png").read_bytes()).hexdigest(),
        "guest_reset_count": 0,
        "normal_quit_released_os_allocation": True,
        "usual_smartpad_restored": True,
    }
    (run / "app-form-summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
