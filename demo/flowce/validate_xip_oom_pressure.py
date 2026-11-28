"""Reproduce the 100 KB Newlib heap pressure failure through FlowEVO's UI.

This validator intentionally expects a reset. It is diagnostic evidence, not a
release test or evidence that the OOM bridge is safe on hardware.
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
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state
from demo.flowce.validate_xip_archive_session import guest
from demo.flowce.validate_xip_on_irq import symbol


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    direct = json.loads((run / "direct-summary.json").read_text())
    if not (startup.get("oom_trial") and startup.get("owned_work_trial") and
            startup.get("xip_scan_trial") and startup["heap_bytes"] == 100000 and
            direct["upstream_graph_parabola"] and direct["graph_table"]):
        raise RuntimeError("requires a passing 100 KB OOM trial build")
    elf = run / "attempt-0.elf"
    actual = int(startup["actual_data_base"], 16)
    linked = int(startup["linked_data_base"], 16)

    def data(name: str) -> int:
        return actual + symbol(elf, name) - linked

    flash = run / "oom-pressure.flash"
    shutil.copyfile(run / "main-direct-third.flash", flash)
    polynomial = guest(run, "oom-polynomial", flash,
                       run / "main-direct-third.state",
                       "xton power 9 9 right sub 1 enter wait=300", 600_000_000)
    ready = guest(run, "oom-factor-ready", flash, polynomial,
                  "yequ wait=300 down down enter wait=300", 300_000_000)
    watch_state = run / "oom-hit.state"
    watch = subprocess.run(
        [str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
         "--load-state", str(ready), "--keys", "enter wait=600",
         "--watch-write", f"0x{data('oom_hit'):08x}",
         "--max-cycles", "1200000000", "--save-state", str(watch_state)],
        cwd=ROOT, capture_output=True, text=True)
    watch_log = watch.stdout + watch.stderr
    (run / "oom-hit.log").write_text(watch_log)
    if (watch.returncode or "stop: watchpoint" not in watch_log or
            "resets: 0 (" not in watch_log):
        raise RuntimeError(f"OOM signal watch failed: {watch_log[-600:]}")

    names = ("evo_oom_pressure_triggers", "evo_oom_free_at_trigger",
             "evo_oom_reserve_releases", "evo_oom_retry_failures",
             "evo_oom_trigger_size", "oom_hit", "oom_reserve")
    values = {}
    for name in names:
        addr = data(name)
        size = 1 if name == "oom_hit" else 4
        raw = dump_state(watch_state, flash, addr, addr + size,
                         run / f"oom-{name}.bin")
        values[name] = int.from_bytes(raw, "little")
    if not (values["evo_oom_pressure_triggers"] == 1 and
            values["evo_oom_reserve_releases"] == 1 and
            values["oom_hit"] == 1 and values["oom_reserve"] == 0 and
            values["evo_oom_free_at_trigger"] > 0 and
            values["evo_oom_retry_failures"] == 0):
        raise RuntimeError(f"unexpected OOM state: {values}")

    server = subprocess.Popen(
        [str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
         "--load-state", str(watch_state), "--gdb", "0"],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert server.stderr is not None
        first = server.stderr.readline()
        port = re.search(r"127\.0\.0\.1:(\d+)", first)
        if not port:
            raise RuntimeError(f"GDB server failed: {first}")
        gdb = subprocess.run(
            ["arm-none-eabi-gdb", "-q", "-batch",
             "-ex", f"target remote 127.0.0.1:{port[1]}",
             "-ex", "break *0x100bcde0", "-ex", "continue",
             "-ex", "x/wx 0xe000ede4", "-ex", "detach"],
            cwd=ROOT, capture_output=True, text=True, timeout=40)
        fault_log = gdb.stdout + gdb.stderr
        (run / "oom-fault.gdb.txt").write_text(fault_log)
        if (gdb.returncode or "Breakpoint 1, 0x100bcde0" not in fault_log or
                not re.search(r"0xe000ede4:\s+0x00000048", fault_log)):
            raise RuntimeError(f"unexpected fault trace: {fault_log[-600:]}")
    finally:
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()

    reset = subprocess.run(
        [str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
         "--load-state", str(watch_state), "--max-cycles", "1200000000",
         "--save-state", str(run / "oom-after-reset.state")],
        cwd=ROOT, capture_output=True, text=True)
    reset_log = reset.stdout + reset.stderr
    (run / "oom-after-reset.log").write_text(reset_log)
    if reset.returncode or "resets: 1 (" not in reset_log:
        raise RuntimeError(f"expected reset after OOM signal: {reset_log[-600:]}")

    result = {
        "firmware_version": "7.1.0.4421",
        "diagnostic_only": True,
        "physical_hardware_tested": False,
        "image_sha256": hashlib.sha256((run / "attempt-0.bin").read_bytes()).hexdigest(),
        "heap_bytes": startup["heap_bytes"],
        "input": "factor(X^99-1) through original FlowEVO F1 Algebra menu",
        "normal_graph_and_menu_suite": "passed",
        "pressure_signal": values,
        "guest_reset_after_signal": True,
        "secure_fault_handler": "0x100bcde0",
        "secure_fault_status": "0x48",
        "interpretation": "early OOM signal and one reserve release did not prevent a later reset",
    }
    (run / "oom-pressure-verify.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
