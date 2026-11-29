"""Check timed ON cancellation and callback restoration in the FlowEVO image.

This is a guest USB-installed OS 7.1.0.4421 emulator trial. The source image
must have EVO_MAIN_ON_TRIAL=1 and an owned callback fiber; it is not a
physical-hardware acceptance result.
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
import tempfile

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state
from demo.flowce.probe_main_session import parse_record
from demo.flowce.probe_main_session_archive import records
from demo.flowce.validate_xip_on_cancel import last_lines
from demo.flowce.validate_xip_on_irq import ORIGINAL, SLOT, symbol


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    source = args.run_dir.resolve()
    startup = json.loads((source / "startup-summary.json").read_text())
    lifecycle = json.loads((source / "callback-fiber-summary.json").read_text())
    if not all(startup.get(key) for key in (
            "on_trial", "callback_fiber_trial", "owned_pic_data_trial",
            "owned_work_trial", "xip_reloc_trial", "xip_scan_trial",
            "main1_traced")) or startup.get("fiber_state") != 1:
        raise RuntimeError("source is not an ON-enabled owned callback image")
    image = source / "attempt-0.bin"
    image_hash = hashlib.sha256(image.read_bytes()).hexdigest()
    if (lifecycle.get("image_sha256") != image_hash or
            not lifecycle.get("guest_usb_delivery") or
            not lifecycle.get("quit_released_category0_allocation") or
            not lifecycle.get("fresh_boot_session_restored") or
            lifecycle.get("guest_resets_each_step") != 0 or
            not lifecycle.get("usual_smartpad_reopened")):
        raise RuntimeError("callback lifecycle did not pass for this image")

    work = pathlib.Path(tempfile.mkdtemp(prefix="callback-on-", dir=ROOT / ".build/flowce"))
    original_flash = source / "before-smartpad.flash"
    splash_state = source / "startup-progress-0.state"
    flash = work / "ready.flash"
    shutil.copyfile(original_flash, flash)
    elf = source / "attempt-0.elf"
    data_delta = int(startup["actual_data_base"], 16) - int(startup["linked_data_base"], 16)

    def address(name: str) -> int:
        return symbol(elf, name) + data_delta

    def word(state: pathlib.Path, nv: pathlib.Path, addr: int, label: str) -> int:
        raw = dump_state(state, nv, addr, addr + 4, work / f"{label}.bin")
        return int.from_bytes(raw, "little")

    def step(label: str, nv: pathlib.Path, state: pathlib.Path,
             keys: str, cycles: int, watch: int | None = None) -> tuple[pathlib.Path, str]:
        target = work / f"{label}.state"
        command = [str(CLI), "run", str(BUNDLE), "--flash-file", str(nv),
                   "--load-state", str(state), "--keys", keys,
                   "--max-cycles", str(cycles), "--save-state", str(target)]
        if watch is None:
            command += ["--screenshot", str(work / f"{label}.png")]
        else:
            command += ["--watch-write", f"0x{watch:08x}"]
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        report = result.stdout + result.stderr
        (work / f"{label}.log").write_text(report)
        expected_stop = "stop: cycle-limit" if watch is None else "stop: watchpoint"
        if result.returncode or expected_stop not in report or "resets: 0" not in report:
            raise RuntimeError(f"{label} failed: {report[-650:]}")
        return target, report

    polynomial, _ = step("polynomial", flash, splash_state,
                         "5 wait=300 xton power 9 9 right sub 1 enter wait=300",
                         1_200_000_000)
    expression = last_lines(work, polynomial, flash, address, "polynomial")
    if expression != ["x^(99)-1", "x^99-1"]:
        raise RuntimeError(f"unexpected polynomial: {expression}")
    ready, _ = step("factor-ready", flash, polynomial,
                    "alpha yequ wait=300 down down enter wait=300", 600_000_000)

    control_flash = work / "control.flash"
    timed_flash = work / "timed.flash"
    watch_flash = work / "watch.flash"
    for target in (control_flash, timed_flash, watch_flash):
        shutil.copyfile(flash, target)
    control, _ = step("control", control_flash, ready, "enter wait=600", 1_200_000_000)
    control_lines = last_lines(work, control, control_flash, address, "control")
    if (control_lines[0] != "factor(ans())" or
            not control_lines[1].startswith("(x-1)*") or
            "x^60" not in control_lines[1] or
            word(control, control_flash, address("evo_on_presses"), "control-presses") != 0):
        raise RuntimeError(f"uncancelled control differed: {control_lines}")

    timed, _ = step("timed", timed_flash, ready,
                    "enter wait=300 on wait=600", 1_200_000_000)
    timed_lines = last_lines(work, timed, timed_flash, address, "timed")
    presses = word(timed, timed_flash, address("evo_on_presses"), "timed-presses")
    consumed = word(timed, timed_flash, address("evo_on_consumed"), "timed-consumed")
    if timed_lines != ["factor(ans())", "Interrupted"] or (presses, consumed) != (1, 1):
        raise RuntimeError(f"ON did not interrupt Giac: {timed_lines}, {presses}, {consumed}")

    watched, report = step("on-write", watch_flash, ready,
                           "enter wait=300 on wait=600", 1_200_000_000,
                           address("evo_on_presses"))
    match = re.search(r"stop: watchpoint pc=0x([0-9a-f]+) cycles=(\d+) "
                      rf"addr=0x{address('evo_on_presses'):08x} "
                      r"dir=Write value=0x00000001", report)
    phase = word(watched, watch_flash, address("focus_phase"), "on-phase")
    hook = word(watched, watch_flash,
                address("_ZN4giac14control_c_hookE"), "on-hook")
    expected_hook = (symbol(elf, "_Z15focus_busy_tickv") + int(startup["flash_delta"])) | 1
    if not match or phase != 81 or hook != expected_hook:
        raise RuntimeError(f"ON missed native evaluation: phase={phase}, hook={hook:#x}")

    quit_state, _ = step("quit", timed_flash, timed,
                         "yequ wait=300", 300_000_000)
    slot = word(quit_state, timed_flash, SLOT, "quit-on-slot")
    saved = records(timed_flash.read_bytes())
    latest = max(saved, key=lambda item: item["generation"]) if saved else None
    history = [row["text"] for row in parse_record(latest["bytes"])["rows"]] if latest else []
    if (slot != ORIGINAL or
            word(quit_state, timed_flash, 0x200A75E0, "quit-smartpad-slot") != 0x00674390 or
            word(quit_state, timed_flash, 0x2009B21C, "quit-allocation") != 0 or
            word(quit_state, timed_flash, 0x2009C798, "quit-path") != 0x71 or
            history[-2:] != timed_lines):
        raise RuntimeError(f"Quit left a callback or lost history: ON={slot:#x}, {history}")
    reopened, _ = step("reopen", timed_flash, quit_state,
                       "down down down right right enter wait=300", 450_000_000)
    if (word(reopened, timed_flash, SLOT, "reopen-on-slot") != ORIGINAL or
            word(reopened, timed_flash, 0x200A75E0, "reopen-smartpad-slot") != 0x00674390):
        raise RuntimeError("usual SmartPad did not reopen with original ON callback")

    summary = {
        "firmware_version": "7.1.0.4421",
        "image_sha256": image_hash,
        "guest_delivery": "USB Archive module, SmartPad callback",
        "control_result": control_lines[1],
        "cancel_result": timed_lines[1],
        "cancel_screen_sha256": hashlib.sha256((work / "timed.png").read_bytes()).hexdigest(),
        "on_watch_cycle": int(match[2]),
        "on_during_giac_phase": phase,
        "native_giac_hook": f"0x{hook:08x}",
        "on_presses": presses,
        "on_consumed": consumed,
        "original_on_callback_after_quit": f"0x{slot:08x}",
        "session_saved_interrupted_result": history[-2:] == timed_lines,
        "usual_smartpad_reopened": True,
        "guest_resets_each_step": 0,
        "physical_hardware": "untested",
    }
    output = json.dumps(summary, indent=2) + "\n"
    (work / "summary.json").write_text(output)
    (source / "callback-on-summary.json").write_text(output, encoding="utf-8")
    print(output, end="")
    print(f"evidence_dir: {work}")


if __name__ == "__main__":
    main()
