"""Exercise the OS 7.1 ON callback from a running FlowEVO emulator image.

This checks interrupt entry and restoration. It does not prove that Giac
cancelled a calculation or that the callback slot is safe on hardware.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import shutil
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state
from demo.flowce.validate_xip_archive_session import guest

ORIGINAL = 0x0015F121
SLOT = 0x200102B4


def symbol(elf: pathlib.Path, name: str) -> int:
    output = subprocess.check_output(["arm-none-eabi-nm", str(elf)], text=True)
    match = re.search(rf"^([0-9a-f]+) [A-Za-z] {re.escape(name)}$", output, re.M)
    if not match:
        raise RuntimeError(f"missing {name} in {elf}")
    return int(match[1], 16)


def word(run: pathlib.Path, state: pathlib.Path, flash: pathlib.Path,
         address: int, name: str) -> int:
    raw = dump_state(state, flash, address, address + 4, run / f"on-{name}.bin")
    return int.from_bytes(raw, "little")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("on_trial") and startup.get("xip_scan_trial") and
            startup.get("owned_work_trial") and startup.get("direct_poll")):
        raise RuntimeError("requires an ON-enabled owned XIP direct guest run")

    initial_state = run / "main-direct-third.state"
    initial_flash = run / "main-direct-third.flash"
    on_flash = run / "on-verify.flash"
    shutil.copyfile(initial_flash, on_flash)
    linked_data = int(startup["linked_data_base"], 16)
    actual_data = int(startup["actual_data_base"], 16)
    flash_delta = int(startup["flash_delta"])
    elf = run / "attempt-0.elf"

    def data(name: str) -> int:
        return actual_data + symbol(elf, name) - linked_data

    expected_callback = (symbol(elf, "evo_on_irq") + flash_delta) | 1
    before_slot = word(run, initial_state, initial_flash, SLOT, "before-slot")
    before_count = word(run, initial_state, initial_flash,
                        data("evo_on_presses"), "before-count")
    before_failures = word(run, initial_state, initial_flash,
                           data("evo_on_install_failures"), "before-failures")
    if before_slot != expected_callback or before_failures:
        raise RuntimeError("ON callback not installed at the relocated image address")

    after_state = guest(run, "on-active", on_flash, initial_state,
                        "on wait=500", 500_000_000)
    after_slot = word(run, after_state, on_flash, SLOT, "after-slot")
    after_count = word(run, after_state, on_flash,
                       data("evo_on_presses"), "after-count")
    if after_slot != expected_callback or after_count != before_count + 1:
        raise RuntimeError("ON IRQ did not run exactly once or changed its callback")

    trace_flash = run / "on-trace.flash"
    shutil.copyfile(initial_flash, trace_flash)
    trace_start = expected_callback & ~1
    trace = subprocess.run(
        [str(CLI), "run", str(BUNDLE), "--flash-file", str(trace_flash),
         "--load-state", str(initial_state), "--keys", "on wait=100",
         "--max-cycles", "15000000", "--trace-range",
         f"{trace_start:08x}..{trace_start + 0x40:08x}"],
        cwd=ROOT, capture_output=True, text=True)
    trace_output = trace.stdout + trace.stderr
    (run / "on-native-trace.log").write_text(trace_output)
    for instruction in ("push.w {r4, r5, r9, lr}",
                        "add.w r9, r4, #8", "bl ", "str r3, [r2]",
                        "pop.w {r4, r5, r9, lr}", "bx r3"):
        if instruction not in trace_output:
            raise RuntimeError(f"ON native trace missing {instruction}")
    if trace.returncode or "resets: 0 (" not in trace_output:
        raise RuntimeError("ON trace run reset or failed")

    # The Quit validator also checks the SmartPad screen, its callback, and
    # OS-owned allocation release. It consumes the saved ON state and flash.
    subprocess.run([sys.executable, str(pathlib.Path(__file__).with_name(
        "validate_pic_owned_data.py")), str(run)], check=True,
        stdout=subprocess.DEVNULL)
    subprocess.run([sys.executable, str(pathlib.Path(__file__).with_name(
        "probe_main_quit.py")), str(run), "--start-flash", str(on_flash),
        "--start-state", str(after_state)], check=True, stdout=subprocess.DEVNULL)
    quit_slot = word(run, run / "quit-smartpad.state",
                     run / "quit-smartpad.flash", SLOT, "quit-slot")
    reopen_slot = word(run, run / "quit-reopen.state",
                       run / "quit-reopen.flash", SLOT, "reopen-slot")
    if quit_slot != ORIGINAL or reopen_slot != ORIGINAL:
        raise RuntimeError("original ON callback not restored after Quit")

    result = {
        "firmware_version": "7.1.0.4421",
        "diagnostic_only": True,
        "hardware_tested": False,
        "original_callback": f"0x{ORIGINAL:08x}",
        "installed_callback": f"0x{expected_callback:08x}",
        "on_press_count_before": before_count,
        "on_press_count_after": after_count,
        "install_failures": before_failures,
        "quit_callback": f"0x{quit_slot:08x}",
        "reopen_callback": f"0x{reopen_slot:08x}",
        "guest_reset_count": 0,
        "native_irq_trace": True,
        "giac_cancellation_proven": False,
    }
    (run / "on-irq-verify.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
