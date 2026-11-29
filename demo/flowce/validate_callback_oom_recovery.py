"""Compare guarded and unguarded 150 KB FlowEVO callback images in the guest.

Both images must be built with the same owned XIP settings and delivered via
the guest USB/Archive path. This is an emulator replay, not hardware approval.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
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
from demo.flowce.validate_xip_on_irq import symbol


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("guarded_run", type=pathlib.Path)
    parser.add_argument("unguarded_run", type=pathlib.Path)
    args = parser.parse_args()
    guarded = args.guarded_run.resolve()
    unguarded = args.unguarded_run.resolve()
    summaries = [json.loads((run / "startup-summary.json").read_text())
                 for run in (guarded, unguarded)]
    for run, info, expected_guard in zip((guarded, unguarded), summaries, (True, False)):
        if (not all(info.get(key) for key in
                    ("callback_fiber_trial", "owned_pic_data_trial", "owned_work_trial",
                     "xip_reloc_trial", "xip_scan_trial", "main1_traced")) or
                info.get("fiber_state") != 1 or info.get("heap_bytes") != 150000 or
                info.get("oom_trial") is not expected_guard or
                (expected_guard and info.get("oom_headroom_bytes") != 60000) or
                not all((run / name).is_file() for name in
                        ("attempt-0.bin", "attempt-0.elf", "before-smartpad.flash",
                         "startup-progress-0.state"))):
            raise RuntimeError(f"incompatible callback image: {run}")
    lifecycle = json.loads((guarded / "callback-fiber-summary.json").read_text())
    guarded_hash = hashlib.sha256((guarded / "attempt-0.bin").read_bytes()).hexdigest()
    if (lifecycle.get("image_sha256") != guarded_hash or
            lifecycle.get("guest_resets_each_step") != 0 or
            not lifecycle.get("fresh_boot_session_restored") or
            not lifecycle.get("usual_smartpad_reopened")):
        raise RuntimeError("guarded image has not passed the callback lifecycle")

    work = pathlib.Path(tempfile.mkdtemp(prefix="callback-oom-", dir=ROOT / ".build/flowce"))

    def address(run: pathlib.Path, info: dict, name: str) -> int:
        delta = int(info["actual_data_base"], 16) - int(info["linked_data_base"], 16)
        return symbol(run / "attempt-0.elf", name) + delta

    def word(run: pathlib.Path, info: dict, state: pathlib.Path,
             flash: pathlib.Path, name: str, label: str) -> int:
        at = address(run, info, name)
        raw = dump_state(state, flash, at, at + 4, work / f"{label}-{name}.bin")
        return int.from_bytes(raw, "little")

    def fixed_word(state: pathlib.Path, flash: pathlib.Path,
                   at: int, label: str) -> int:
        raw = dump_state(state, flash, at, at + 4, work / f"{label}-{at:08x}.bin")
        return int.from_bytes(raw, "little")

    def step(label: str, flash: pathlib.Path, previous: pathlib.Path,
             keys: str, cycles: int, expected_resets: int = 0,
             break_at: int | None = None) -> pathlib.Path:
        target = work / f"{label}.state"
        command = [str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
                   "--load-state", str(previous), "--keys", keys,
                   "--max-cycles", str(cycles), "--save-state", str(target),
                   "--screenshot", str(work / f"{label}.png")]
        if break_at is not None:
            command += ["--break", f"0x{break_at:08x}"]
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        report = result.stdout + result.stderr
        (work / f"{label}.log").write_text(report)
        stop = "stop: cycle-limit" if break_at is None else f"stop: breakpoint pc=0x{break_at:08x}"
        if result.returncode or stop not in report or f"resets: {expected_resets}" not in report:
            raise RuntimeError(f"{label} failed: {report[-850:]}")
        return target

    def stage(run: pathlib.Path, info: dict, label: str,
              exponent: str) -> tuple[pathlib.Path, pathlib.Path]:
        flash = work / f"{label}.flash"
        shutil.copyfile(run / "before-smartpad.flash", flash)
        polynomial = step(f"{label}-polynomial", flash, run / "startup-progress-0.state",
                          f"5 wait=300 xton power {exponent} right sub 1 enter wait=300",
                          1_200_000_000)
        lines = last_lines(work, polynomial, flash,
                           lambda name: address(run, info, name), f"{label}-polynomial")
        digits = exponent.replace(" ", "")
        if lines != [f"x^({digits})-1", f"x^{digits}-1"]:
            raise RuntimeError(f"{label} entered unexpected expression: {lines}")
        ready = step(f"{label}-ready", flash, polynomial,
                     "alpha yequ wait=300 down down enter wait=300", 600_000_000)
        return flash, ready

    gi, ui = summaries
    gflash, gready = stage(guarded, gi, "guarded", "9 9")
    # Copy the ready flash so the baseline and fault-stop states match their
    # own nonvolatile image even after the baseline reset mutates flash.
    control_flash, control_ready = stage(guarded, gi, "control", "3 0")
    uflash, uready = stage(unguarded, ui, "unguarded", "9 9")
    fault_flash = work / "fault.flash"
    shutil.copyfile(uflash, fault_flash)

    gresult = step("guarded-result", gflash, gready, "enter wait=600", 1_200_000_000)
    glines = last_lines(work, gresult, gflash,
                        lambda name: address(guarded, gi, name), "guarded-result")
    counters = {name: word(guarded, gi, gresult, gflash, name, "guarded-result")
                for name in ("evo_oom_pressure_triggers", "evo_oom_free_at_trigger",
                             "evo_oom_reserve_releases", "evo_oom_retry_failures", "oom_hit")}
    if (glines != ["factor(ans())", "Out of memory"] or
            counters["evo_oom_pressure_triggers"] != 1 or
            not 0 < counters["evo_oom_free_at_trigger"] <= 60000 or
            counters["evo_oom_reserve_releases"] != 1 or
            counters["evo_oom_retry_failures"] != 0 or counters["oom_hit"] != 0):
        raise RuntimeError(f"guarded pressure state differed: {glines}, {counters}")
    recovered = step("recovered", gflash, gresult, "1 add 1 enter wait=600", 700_000_000)
    recovery = last_lines(work, recovered, gflash,
                          lambda name: address(guarded, gi, name), "recovered")
    if recovery != ["1+1", "2"]:
        raise RuntimeError(f"Giac did not recover after OOM: {recovery}")
    second_poly = step("second-polynomial", gflash, recovered,
                       "xton power 9 9 right sub 1 enter wait=300", 1_200_000_000)
    second_expression = last_lines(work, second_poly, gflash,
                                   lambda name: address(guarded, gi, name),
                                   "second-polynomial")
    if second_expression != ["x^(99)-1", "x^99-1"]:
        raise RuntimeError(f"second expression differed: {second_expression}")
    second_ready = step("second-ready", gflash, second_poly,
                        "alpha yequ wait=300 enter wait=300", 600_000_000)
    second_result = step("second-result", gflash, second_ready,
                         "enter wait=600", 1_200_000_000)
    second_lines = last_lines(work, second_result, gflash,
                              lambda name: address(guarded, gi, name), "second-result")
    second_triggers = word(guarded, gi, second_result, gflash,
                           "evo_oom_pressure_triggers", "second")
    second_releases = word(guarded, gi, second_result, gflash,
                           "evo_oom_reserve_releases", "second")
    if (second_lines != glines or second_triggers != 2 or second_releases != 2 or
            word(guarded, gi, second_result, gflash, "evo_oom_retry_failures", "second") != 0):
        raise RuntimeError(f"second OOM did not recover: {second_lines}, "
                           f"triggers={second_triggers}, releases={second_releases}")
    quit_state = step("quit", gflash, second_result, "yequ wait=300", 300_000_000)
    saved = records(gflash.read_bytes())
    latest = max(saved, key=lambda item: item["generation"]) if saved else None
    history = [row["text"] for row in parse_record(latest["bytes"])["rows"]] if latest else []
    if (fixed_word(quit_state, gflash, 0x200A75E0, "quit") != 0x00674390 or
            fixed_word(quit_state, gflash, 0x2009B21C, "quit") != 0 or
            fixed_word(quit_state, gflash, 0x2009C798, "quit") != 0x71 or
            history[-8:] != glines + recovery + second_expression + second_lines):
        raise RuntimeError(f"guarded Quit lost history or hook: {history}")
    reopened = step("reopen", gflash, quit_state,
                    "down down down right right enter wait=300", 450_000_000)
    if fixed_word(reopened, gflash, 0x200A75E0, "reopen") != 0x00674390:
        raise RuntimeError("usual SmartPad did not reopen")

    control = step("control-result", control_flash, control_ready,
                   "enter wait=600", 1_200_000_000)
    control_lines = last_lines(work, control, control_flash,
                               lambda name: address(guarded, gi, name), "control-result")
    control_triggers = word(guarded, gi, control, control_flash,
                            "evo_oom_pressure_triggers", "control")
    if (control_lines[0] != "factor(ans())" or
            not control_lines[1].startswith("(x-1)*") or
            control_triggers != 0):
        raise RuntimeError(f"smaller control differed: {control_lines}, {control_triggers}")

    baseline = step("unguarded-reset", uflash, uready,
                    "enter wait=600", 1_200_000_000, expected_resets=1)
    fault = step("unguarded-fault", fault_flash, uready,
                 "enter wait=600", 1_200_000_000, break_at=0x100BCDE0)
    summary = {
        "firmware_version": "7.1.0.4421",
        "delivery": "guest USB Archive module, SmartPad callback",
        "guarded_image_sha256": guarded_hash,
        "unguarded_image_sha256": hashlib.sha256(
            (unguarded / "attempt-0.bin").read_bytes()).hexdigest(),
        "heap_bytes": 150000,
        "guard_headroom_bytes": 60000,
        "guarded_result": glines,
        "guarded_counters": counters,
        "recovery_result": recovery,
        "second_oom_result": second_lines,
        "second_pressure_triggers": second_triggers,
        "second_reserve_releases": second_releases,
        "saved_history_tail": history[-8:],
        "control_result": control_lines[1],
        "control_pressure_triggers": control_triggers,
        "quit_released_os_allocation": True,
        "usual_smartpad_reopened": True,
        "unguarded_reset_count": 1,
        "unguarded_fault_pc": "0x100bcde0",
        "screenshots_sha256": {label: hashlib.sha256((work / f"{label}.png").read_bytes()).hexdigest()
                               for label in ("guarded-result", "recovered", "unguarded-reset")},
        "physical_hardware": "untested",
    }
    (work / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    print(f"evidence_dir: {work}")


if __name__ == "__main__":
    main()
