"""Replay the owned PIC FlowEVO callback fiber through guest keys and Quit.

This validates only the supplied OS in the emulator. It does not produce a
hardware installer or establish physical stack and allocation stability.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from validate_launcher_hook import read_word

BUNDLE = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
CLI = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"


def checked(command: list[str]) -> str:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"{command[:5]} failed: {(result.stdout + result.stderr)[-1000:]}")
    return result.stdout + result.stderr


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path,
                        help="evidence_dir from probe_phase3_guest.py --main-fiber")
    args = parser.parse_args()
    source = args.run_dir.resolve()
    startup = json.loads((source / "startup-summary.json").read_text())
    if not all(startup.get(key) for key in (
            "callback_fiber_trial", "owned_pic_data_trial", "owned_work_trial",
            "xip_reloc_trial", "xip_scan_trial", "main1_traced")):
        raise RuntimeError("source is not an owned XIP callback-fiber startup")
    if startup["fiber_state"] != 1 or startup["key_waits"] < 1:
        raise RuntimeError("source fiber is not waiting at the splash")

    state = source / "startup-progress-0.state"
    flash = source / "callback-fiber-verify.flash"
    if not all(path.is_file() for path in (state, source / "before-smartpad.flash")):
        raise RuntimeError("source state or matching flash is missing")
    shutil.copyfile(source / "before-smartpad.flash", flash)
    linked_entry = int(startup["linked_address"], 16)
    symbol_sets = [(candidate, checked(["arm-none-eabi-nm", str(candidate)]))
                   for candidate in sorted(source.glob("attempt-*.elf"))]
    selected = [(candidate, symbols) for candidate, symbols in symbol_sets
                if re.search(rf"^{linked_entry:08x} T evo_entry$", symbols, re.M)]
    if len(selected) != 1:
        raise RuntimeError("could not identify the linked ELF for the selected image")
    elf, symbols = selected[0]
    linked_data = int(startup["linked_data_base"], 16)
    actual_data = int(startup["actual_data_base"], 16)

    def address(symbol: str) -> int:
        match = re.search(rf"^([0-9a-f]+) [A-Za-z] {re.escape(symbol)}$",
                          symbols, re.M)
        if not match:
            raise RuntimeError(f"missing symbol {symbol}")
        return int(match[1], 16) - linked_data + actual_data

    def word(saved: pathlib.Path, at: int) -> int:
        return read_word(CLI, BUNDLE, flash, saved, at)[0]

    def step(label: str, previous: pathlib.Path, keys: str,
             cycles: int) -> pathlib.Path:
        target = source / f"callback-{label}.state"
        screenshot = source / f"callback-{label}.png"
        report = checked([str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
                          "--load-state", str(previous), "--keys", keys,
                          "--max-cycles", str(cycles), "--save-state", str(target),
                          "--screenshot", str(screenshot)])
        (source / f"callback-{label}.txt").write_text(report, encoding="utf-8")
        if "stop: cycle-limit" not in report or "resets: 0" not in report:
            raise RuntimeError(f"{label} did not complete without guest reset: {report[-300:]}")
        return target

    five = step("five", state, "5 wait=300", 250_000_000)
    five_returns = word(five, address("evo_input_returns"))
    five_events = word(five, address("evo_main_guest_key_events"))
    five_yields = word(five, address("evo_ce_input_yields"))
    five_resumes = word(five, address("evo_ce_input_resumes"))
    if (five_returns < 1 or five_events < 1 or five_yields < 1 or five_resumes < 1 or
            word(five, address("evo_main_fiber_state_code")) != 1 or
            word(five, 0x200A75E0) != 0x2009C7A0 or
            word(five, 0x2009C7B8) != 0x4D41494E or
            word(five, 0x2009C7C0) != actual_data or
            word(five, 0x2009B21C) != actual_data - 8):
        raise RuntimeError("5 did not resume the same owned fiber and hook")

    one = step("one", five, "1 wait=300", 250_000_000)
    one_returns = word(one, address("evo_input_returns"))
    one_events = word(one, address("evo_main_guest_key_events"))
    if (one_returns <= five_returns or one_events <= five_events or
            word(one, address("evo_main_fiber_state_code")) != 1):
        raise RuntimeError("1 did not reach the editor through a second callback")

    quit_state = step("quit", one, "yequ wait=300", 250_000_000)
    if (word(quit_state, 0x200A75E0) != 0x00674390 or
            word(quit_state, 0x2009C7B4) != 0 or
            word(quit_state, 0x2009C7B8) != 0 or
            word(quit_state, 0x2009C7BC) != 0x52535452 or
            word(quit_state, 0x2009C7C0) != 0 or
            word(quit_state, 0x2009B21C) != 0):
        raise RuntimeError("Quit did not restore SmartPad and release the allocation")

    reopened = step("reopen", quit_state,
                    "down down down right right enter wait=300", 450_000_000)
    if word(reopened, 0x200A75E0) != 0x00674390:
        raise RuntimeError("original SmartPad was not retained on reopen")
    screenshots = {label: source / f"callback-{label}.png"
                   for label in ("five", "one", "quit", "reopen")}
    hashes = {label: hashlib.sha256(path.read_bytes()).hexdigest()
              for label, path in screenshots.items()}
    if len(set(hashes.values())) != 4:
        raise RuntimeError("editor, typed key, Home, and SmartPad screens did not differ")
    result = {
        "firmware_version": "7.1.0.4421", "emulator_only": True,
        "guest_usb_delivery": True, "main1_traced": True,
        "archive_address": startup["archive_address"],
        "owned_data_base": startup["actual_data_base"],
        "five_input_returns": five_returns, "five_key_events": five_events,
        "five_fiber_yields": five_yields, "five_fiber_resumes": five_resumes,
        "one_input_returns": one_returns, "one_key_events": one_events,
        "quit_restored_original_smartpad": True,
        "quit_released_category0_allocation": True,
        "usual_smartpad_reopened": True, "guest_resets_each_step": 0,
        "screenshots_sha256": hashes,
        "screenshots": {label: str(path) for label, path in screenshots.items()},
        "physical_hardware": "untested",
        "hardware_ready": False,
        "evidence_dir": str(source),
    }
    (source / "callback-fiber-summary.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
