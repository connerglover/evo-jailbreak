"""Compare a real Giac factorization with and without a timed ON press.

The ON run must enter FlowCE's evaluation phase with Giac's cancellation hook
installed, display Interrupted, and still return cleanly to original SmartPad.
This is an OS 7.1.0.4421 emulator diagnostic, not a hardware package.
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
from collections.abc import Callable

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state
from demo.flowce.validate_xip_archive_session import guest
from demo.flowce.validate_xip_on_irq import ORIGINAL, SLOT, symbol

POLYNOMIAL = "xton power 3 0 right sub 1 enter wait=300"
FACTOR_MENU = "yequ wait=300 down down enter wait=300"
FACTOR_CONTROL = "enter wait=600"
FACTOR_CANCEL = "enter wait=200 on wait=600"


def read(run: pathlib.Path, state: pathlib.Path, flash: pathlib.Path,
         address: int, size: int, label: str) -> bytes:
    return dump_state(state, flash, address, address + size,
                      run / f"cancel-{label}.bin")


def word(run: pathlib.Path, state: pathlib.Path, flash: pathlib.Path,
         address: int, label: str) -> int:
    return int.from_bytes(read(run, state, flash, address, 4, label), "little")


def last_lines(run: pathlib.Path, state: pathlib.Path, flash: pathlib.Path,
               data_address: Callable[[str], int], label: str) -> list[str]:
    count = word(run, state, flash, data_address("Last_Line"), f"{label}-count")
    line_array = word(run, state, flash, data_address("Line"), f"{label}-array")
    if count < 2 or count > 256 or not 0x20000000 <= line_array < 0x20180000:
        raise RuntimeError(f"invalid FlowCE history: {count}, {line_array:#x}")
    lines = []
    for index in (count - 2, count - 1):
        pointer = word(run, state, flash, line_array + 16 * index,
                       f"{label}-pointer-{index}")
        if not 0x20000000 <= pointer < 0x20180000:
            raise RuntimeError(f"invalid FlowCE line pointer {pointer:#x}")
        raw = read(run, state, flash, pointer, 512, f"{label}-line-{index}")
        lines.append(raw.split(b"\0", 1)[0].decode("utf-8", "replace"))
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("on_trial") and startup.get("xip_scan_trial") and
            startup.get("owned_work_trial") and startup.get("direct_poll")):
        raise RuntimeError("requires an ON-enabled owned XIP direct guest run")
    elf = run / "attempt-0.elf"
    linked_data = int(startup["linked_data_base"], 16)
    actual_data = int(startup["actual_data_base"], 16)
    delta = int(startup["flash_delta"])

    def data(name: str) -> int:
        return actual_data + symbol(elf, name) - linked_data

    ready_flash = run / "cancel-ready.flash"
    shutil.copyfile(run / "main-direct-third.flash", ready_flash)
    polynomial = guest(run, "cancel-polynomial", ready_flash,
                       run / "main-direct-third.state", POLYNOMIAL, 600_000_000)
    ready = guest(run, "cancel-factor-ready", ready_flash, polynomial,
                  FACTOR_MENU, 300_000_000)
    if word(run, ready, ready_flash, data("evo_on_presses"), "ready-presses"):
        raise RuntimeError("ON was pressed while staging the control calculation")

    control_flash = run / "cancel-control.flash"
    timed_flash = run / "cancel-timed.flash"
    watch_flash = run / "cancel-watch.flash"
    for target in (control_flash, timed_flash, watch_flash):
        shutil.copyfile(ready_flash, target)
    control = guest(run, "cancel-control", control_flash, ready,
                    FACTOR_CONTROL, 1_200_000_000)
    control_lines = last_lines(run, control, control_flash, data, "control")
    if (control_lines[0] != "factor(ans())" or
            not control_lines[1].startswith("(x-1)*(x+1)*") or
            "x^8" not in control_lines[1]):
        raise RuntimeError(f"uncancelled factorization did not finish: {control_lines}")

    timed = guest(run, "cancel-timed", timed_flash, ready,
                  FACTOR_CANCEL, 1_200_000_000)
    timed_lines = last_lines(run, timed, timed_flash, data, "timed")
    presses = word(run, timed, timed_flash, data("evo_on_presses"), "timed-presses")
    consumed = word(run, timed, timed_flash, data("evo_on_consumed"), "timed-consumed")
    if timed_lines != ["factor(ans())", "Interrupted"] or (presses, consumed) != (1, 1):
        raise RuntimeError(f"Giac did not consume ON and interrupt: {timed_lines}, "
                           f"presses={presses}, consumed={consumed}")

    watch_state = run / "cancel-on-write.state"
    watch_address = data("evo_on_presses")
    watch = subprocess.run(
        [str(CLI), "run", str(BUNDLE), "--flash-file", str(watch_flash),
         "--load-state", str(ready), "--keys", FACTOR_CANCEL,
         "--watch-write", f"0x{watch_address:08x}",
         "--max-cycles", "1200000000", "--save-state", str(watch_state)],
        cwd=ROOT, capture_output=True, text=True)
    watch_log = watch.stdout + watch.stderr
    (run / "cancel-on-write.log").write_text(watch_log)
    watch_match = re.search(r"stop: watchpoint pc=0x([0-9a-f]+) cycles=(\d+) "
                            rf"addr=0x{watch_address:08x} dir=Write value=0x00000001",
                            watch_log)
    if watch.returncode or not watch_match or "resets: 0 (" not in watch_log:
        raise RuntimeError(f"ON watchpoint did not trigger cleanly: {watch_log[-600:]}")
    busy_hook = word(run, watch_state, watch_flash,
                     data("_ZN4giac14control_c_hookE"), "watch-hook")
    focus_phase = word(run, watch_state, watch_flash,
                       data("focus_phase"), "watch-phase")
    expected_hook = (symbol(elf, "_Z15focus_busy_tickv") + delta) | 1
    if busy_hook != expected_hook or focus_phase != 81:
        raise RuntimeError(f"ON was outside Giac evaluation: "
                           f"hook={busy_hook:#x}, phase={focus_phase}")

    subprocess.run([sys.executable, str(pathlib.Path(__file__).with_name(
        "validate_pic_owned_data.py")), str(run)], check=True,
        stdout=subprocess.DEVNULL)
    subprocess.run([sys.executable, str(pathlib.Path(__file__).with_name(
        "probe_main_quit.py")), str(run), "--start-flash", str(timed_flash),
        "--start-state", str(timed)], check=True, stdout=subprocess.DEVNULL)
    quit_slot = word(run, run / "quit-reopen.state", run / "quit-reopen.flash",
                     SLOT, "quit-on-slot")
    if quit_slot != ORIGINAL:
        raise RuntimeError("Quit did not restore the original ON callback")
    quit_result = json.loads((run / "quit-summary.json").read_text())
    if not (quit_result["upstream_quit_to_original_smartpad"] and
            quit_result["os_allocator_lifecycle"]["firmware_release_traced"]):
        raise RuntimeError("Quit did not restore SmartPad and release OS memory")

    result = {
        "firmware_version": "7.1.0.4421",
        "diagnostic_only": True,
        "physical_hardware_tested": False,
        "image_sha256": hashlib.sha256((run / "attempt-0.bin").read_bytes()).hexdigest(),
        "input": "factor(x^30-1) through x^30-1, F1 algebra Factor",
        "control_result": control_lines[1],
        "on_result": timed_lines[1],
        "native_on_presses": presses,
        "native_on_consumed": consumed,
        "on_watch_cycle": int(watch_match[2]),
        "on_during_giac_evaluation_phase": focus_phase,
        "giac_cancel_hook_at_on": f"0x{busy_hook:08x}",
        "original_on_callback_after_quit": f"0x{quit_slot:08x}",
        "smartpad_and_os_allocation_restored": True,
        "guest_reset_count": 0,
    }
    (run / "cancel-verify.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
