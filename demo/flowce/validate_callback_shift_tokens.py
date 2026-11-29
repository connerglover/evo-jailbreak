"""Check completed SmartPad 2nd tokens against FlowCE's pinned key codes."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import shutil
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from PIL import Image

from demo.flowce.audit_main_memory import dump_state
from demo.flowce.validate_xip_archive_session import guest
from demo.flowce.validate_xip_on_irq import symbol

# Matrix positions and completed tokens observed with the OS 7.1.0.4421
# emulator. Expected codes use pinned FlowCE definitions and stock Evo UI.
CASES = {
    "r1c0": (0xe0c9, "KEY_CTRL_F10"),
    "r1c1": (0xe03a, "KEY_CTRL_F9"),
    "r1c2": (0xe0d4, "KEY_CTRL_F8"),
    "r1c3": (0xe0ca, "KEY_CTRL_F7"),
    "r1c7": (0xe00c, "KEY_CTRL_PASTE"),
    "r2c1": (0xe00f, "KEY_SHIFT_ANS"),
    "r2c2": (0xe43c, "KEY_CHAR_EXPN"),
    "r2c3": (0xe43e, "KEY_CHAR_EXPN10"),
    "r2c4": (0xe439, "KEY_CHAR_ROOT"),
    "r2c5": (0xe42d, "KEY_CHAR_POWROOT"),
    "r2c6": (0xe032, "KEY_CHAR_EQUAL"),
    "r3c1": (0xe830, "KEY_LIST1"),
    "r4c1": (0xe831, "KEY_LIST1+1"),
    "r5c1": (0xe832, "KEY_LIST1+2"),
    "r3c2": (0xe833, "KEY_LIST1+3"),
    "r4c2": (0xe834, "KEY_LIST1+4"),
    "r5c2": (0xe835, "KEY_LIST1+5"),
    "r3c3": (0xe870, "KEY_LIST1+6"),
    "r4c3": (0xe871, "KEY_LIST1+7"),
    "r5c3": (0xe872, "KEY_LIST1+8"),
    "r3c4": (0xe40c, "KEY_CHAR_E"),
    "r3c5": (0xe440, "KEY_CHAR_ASIN"),
    "r3c7": (0xe0c0, "KEY_EQW_TEMPLATE"),
    "r4c0": (0xe40e, "KEY_CHAR_IMGNRY"),
    "r4c4": (0xe414, "KEY_CHAR_LBRACE"),
    "r4c5": (0xe442, "KEY_CHAR_ACOS"),
    "r4c6": (0xe02e, "KEY_CTRL_F15"),
    "r4c7": (0xe039, "KEY_CHAR_LIST"),
    "r5c0": (0xe81b, "KEY_CHAR_ANS"),
    "r5c4": (0xe415, "KEY_CHAR_RBRACE"),
    "r5c5": (0xe444, "KEY_CHAR_ATAN"),
    "r6c0": (0xe010, "KEY_CHAR_CR"),
    "r6c2": (0xe413, "KEY_CHAR_RBRCKT"),
    "r6c3": (0xe412, "KEY_CHAR_LBRCKT"),
    "r6c4": (0xe40f, "KEY_CHAR_EXP"),
    "r6c5": (0xe40d, "KEY_CHAR_PI"),
}

Y1_PLOT_SHA256 = "aec9a993adcfe5be74caf12f67cac82214156f67188bf61dba9cc5cabaf73fbc"
ASIN_PLOT_SHA256 = "e43b1a9ff83b113f88bdc015444e2ba79ef05d7c94ec591e8bdaffac8f2cf714"
PI_PLOT_SHA256 = "6a3cefdfd67d8bd235cfafc75e2323e5819f9806da411cd0caccf0e2d782b11a"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("callback_fiber_trial") and startup.get("xip_scan_trial")
            and startup.get("main1_traced")):
        raise RuntimeError("requires a running owned callback image")
    work = run / "callback-shift-tokens"
    work.mkdir(exist_ok=True)
    base_flash = work / "base.flash"
    shutil.copyfile(run / "before-smartpad.flash", base_flash)
    editor = guest(work, "editor", base_flash, run / "startup-progress-0.state",
                   "5 wait=300", 500_000_000)
    elf = run / "attempt-0.elf"
    delta = (int(startup["actual_data_base"], 16) -
             int(startup["linked_data_base"], 16))
    definitions = (run.parent / "phase3/src/k_defs.h").read_text()

    def expected_code(expression: str) -> int:
        name, _, offset = expression.partition("+")
        match = re.search(rf"^#define {name}\s+(0x[0-9a-fA-F]+|\d+)\s*$",
                          definitions, re.M)
        if not match:
            raise RuntimeError(f"missing pinned FlowCE key definition: {name}")
        return int(match[1], 0) + (int(offset) if offset else 0)

    def value(label: str, state: pathlib.Path, flash: pathlib.Path,
              name: str, size: int) -> int:
        address = symbol(elf, name) + delta
        raw = dump_state(state, flash, address, address + size,
                         work / f"{label}-{name}.bin")
        return int.from_bytes(raw, "little")

    def word(label: str, state: pathlib.Path, flash: pathlib.Path,
             address: int) -> int:
        raw = dump_state(state, flash, address, address + 4,
                         work / f"{label}-{address:08x}.bin")
        return int.from_bytes(raw, "little")

    def plot_hash(label: str) -> str:
        with Image.open(work / f"archive-xip-{label}.png") as screenshot:
            return hashlib.sha256(screenshot.convert("RGB").crop(
                (0, 28, 320, 218)).tobytes()).hexdigest()

    results = {}
    for key, (token, code_name) in CASES.items():
        flash = work / f"{key}.flash"
        shutil.copyfile(base_flash, flash)
        state = guest(work, key, flash, editor,
                      f"2nd {key} wait=150", 350_000_000)
        measured = {
            "token": f"0x{value(key, state, flash, 'queue', 2):04x}",
            "flowce_code": value(key, state, flash, "evo_input_last_code", 4),
            "unmapped": value(key, state, flash, "evo_input_unmapped", 4),
        }
        if (measured["token"] != f"0x{token:04x}" or
                measured["flowce_code"] != expected_code(code_name) or
                measured["unmapped"] != 0):
            raise RuntimeError(f"2nd+{key} differs: {measured}, expected {code_name}")
        results[key] = measured
    if plot_hash("r3c1") != Y1_PLOT_SHA256:
        raise RuntimeError("2nd+1 did not insert FlowCE's Y1 shortcut")
    asin_flash = work / "r3c5.flash"
    evaluated = guest(work, "asin-evaluate", asin_flash,
                      work / "archive-xip-r3c5.state",
                      "0 enter wait=500", 600_000_000)
    count = word("asin", evaluated, asin_flash, symbol(elf, "Last_Line") + delta)
    base = word("asin", evaluated, asin_flash, symbol(elf, "Line") + delta)
    history = []
    for index in range(count):
        pointer = word("asin", evaluated, asin_flash, base + index * 16)
        raw = dump_state(evaluated, asin_flash, pointer, pointer + 64,
                         work / f"asin-row-{index}.bin")
        history.append(raw.split(b"\0", 1)[0].decode("latin1"))
    if history != ["asin(0)", "0"] or plot_hash("asin-evaluate") != ASIN_PLOT_SHA256:
        raise RuntimeError(f"2nd+Sin did not evaluate asin(0): {history}")
    quit_state = guest(work, "asin-quit", asin_flash, evaluated,
                       "yequ wait=300", 300_000_000)
    if (word("quit", quit_state, asin_flash, 0x2009c798) != 0x71 or
            word("quit", quit_state, asin_flash, 0x200a75e0) != 0x00674390 or
            word("quit", quit_state, asin_flash, 0x2009b21c) != 0):
        raise RuntimeError("inverse-sine Quit did not restore SmartPad and release RAM")
    pi_flash = work / "pi-evaluate.flash"
    shutil.copyfile(base_flash, pi_flash)
    pi_state = guest(work, "pi-evaluate", pi_flash, editor,
                     "sin 2nd div div 2 right enter wait=600", 900_000_000)
    pi_count = word("pi", pi_state, pi_flash, symbol(elf, "Last_Line") + delta)
    pi_base = word("pi", pi_state, pi_flash, symbol(elf, "Line") + delta)
    pi_history = []
    for index in range(pi_count):
        pointer = word("pi", pi_state, pi_flash, pi_base + index * 16)
        raw = dump_state(pi_state, pi_flash, pointer, pointer + 64,
                         work / f"pi-row-{index}.bin")
        pi_history.append(raw.split(b"\0", 1)[0].decode("latin1"))
    if (pi_history != ["sin((pi)/(2))", "1"] or
            plot_hash("pi-evaluate") != PI_PLOT_SHA256):
        raise RuntimeError(f"2nd+divide did not evaluate sin(pi/2): {pi_history}")
    pi_quit = guest(work, "pi-quit", pi_flash, pi_state,
                    "yequ wait=300", 300_000_000)
    if (word("pi-quit", pi_quit, pi_flash, 0x2009c798) != 0x71 or
            word("pi-quit", pi_quit, pi_flash, 0x200a75e0) != 0x00674390 or
            word("pi-quit", pi_quit, pi_flash, 0x2009b21c) != 0):
        raise RuntimeError("pi calculation Quit did not restore SmartPad")
    report = {
        "firmware_version": "7.1.0.4421", "emulator_only": True,
        "native_image_sha256": hashlib.sha256((run / "attempt-0.bin").read_bytes()).hexdigest(),
        "mapped_shift_chords": results, "mapped_count": len(results),
        "y1_plot_sha256": Y1_PLOT_SHA256,
        "inverse_sine_history": history,
        "inverse_sine_plot_sha256": ASIN_PLOT_SHA256,
        "pi_history": pi_history, "pi_plot_sha256": PI_PLOT_SHA256,
        "normal_quit_released_allocation": True,
        "guest_resets_each_step": 0, "physical_hardware": "untested",
        "evidence_dir": str(work),
    }
    (run / "callback-shift-tokens-summary.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
