"""Check a graceful Factor OOM, subsequent calculation, and native Quit."""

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

from demo.flowce.audit_main_memory import ROOT, dump_state
from demo.flowce.validate_flowevo_hardware_launcher import SMARTPAD_SHA256
from demo.flowce.validate_xip_archive_session import guest
from demo.flowce.validate_xip_on_cancel import last_lines
from demo.flowce.validate_xip_on_irq import symbol

FACTOR30 = (
    "(X-1)*(X+1)*(X^2+X+1)*(X^2-X+1)*(X^4+X^3+X^2+X+1)*"
    "(X^4-X^3+X^2-X+1)*(X^8-X^7+X^5-X^4+X^3-X+1)*"
    "(X^8+X^7-X^5-X^4-X^3+X+1)"
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("owned_work_trial") and startup.get("xip_scan_trial") and
            startup.get("direct_poll") and startup.get("oom_trial") and
            startup["heap_bytes"] in (150000, 200000) and
            startup.get("oom_headroom_bytes") == 60000):
        raise RuntimeError("requires a 150/200 KB owned XIP image with 60 KB OOM headroom")
    elf = run / "attempt-0.elf"
    actual_data = int(startup["actual_data_base"], 16)
    linked_data = int(startup["linked_data_base"], 16)

    def data(name: str) -> int:
        return actual_data + symbol(elf, name) - linked_data

    def value(state: pathlib.Path, flash: pathlib.Path, name: str,
              size: int = 4) -> int:
        address = data(name)
        return int.from_bytes(dump_state(state, flash, address, address + size,
                                         run / f"oom-recovery-{name}.bin"), "little")

    def descriptor(state: pathlib.Path, flash: pathlib.Path,
                   label: str) -> tuple[int, int]:
        raw = dump_state(state, flash, 0x2009b214, 0x2009b250,
                         run / f"oom-recovery-{label}-descriptor.bin")
        return (int.from_bytes(raw[8:12], "little"),
                int.from_bytes(raw[56:60], "little"))

    flash = run / "oom-recovery.flash"
    shutil.copyfile(run / "main-direct-third.flash", flash)
    baseline = descriptor(run / "home.state", run / "before-smartpad.flash", "baseline")
    polynomial = guest(run, "oom-recovery-polynomial", flash,
                       run / "main-direct-third.state",
                       "xton power 9 9 right sub 1 enter wait=300", 600_000_000)
    ready = guest(run, "oom-recovery-ready", flash, polynomial,
                  "yequ wait=300 down down enter wait=300", 300_000_000)
    exhausted = guest(run, "oom-recovery-exhausted", flash, ready,
                      "enter wait=600", 1_200_000_000)
    oom_lines = last_lines(run, exhausted, flash, data, "oom-recovery-exhausted")
    if oom_lines != ["factor(ans())", "Out of memory"]:
        raise RuntimeError(f"Factor did not report OOM: {oom_lines}")
    counters = {name: value(exhausted, flash, name) for name in (
        "evo_oom_pressure_triggers", "evo_oom_free_at_trigger",
        "evo_oom_reserve_releases", "evo_oom_retry_failures", "oom_reserve")}
    counters["oom_hit"] = value(exhausted, flash, "oom_hit", 1)
    if not (counters["evo_oom_pressure_triggers"] == 1 and
            0 < counters["evo_oom_free_at_trigger"] < 60000 and
            counters["evo_oom_reserve_releases"] == 1 and
            counters["evo_oom_retry_failures"] == 0 and
            counters["oom_reserve"] != 0 and counters["oom_hit"] == 0):
        raise RuntimeError(f"OOM reserve or rearm state differs: {counters}")
    recovered = guest(run, "oom-recovery-arithmetic", flash, exhausted,
                      "1 add 1 enter wait=300", 600_000_000)
    recovered_lines = last_lines(run, recovered, flash, data, "oom-recovery-arithmetic")
    if recovered_lines != ["1+1", "2"] or value(
            recovered, flash, "evo_oom_pressure_triggers") != 1:
        raise RuntimeError(f"calculator did not recover after OOM: {recovered_lines}")
    control_flash = run / "oom-recovery-control.flash"
    shutil.copyfile(run / "main-direct-third.flash", control_flash)
    control_poly = guest(run, "oom-recovery-control-poly", control_flash,
                         run / "main-direct-third.state",
                         "xton power 3 0 right sub 1 enter wait=300", 600_000_000)
    control_menu = guest(run, "oom-recovery-control-menu", control_flash,
                         control_poly,
                         "yequ wait=300 down down enter wait=300", 300_000_000)
    control = guest(run, "oom-recovery-control-result", control_flash,
                    control_menu, "enter wait=600", 1_200_000_000)
    control_lines = last_lines(run, control, control_flash, data,
                               "oom-recovery-control")
    if (control_lines != ["factor(ans())", FACTOR30] or
            value(control, control_flash, "evo_oom_pressure_triggers") != 0 or
            value(control, control_flash, "evo_oom_reserve_releases") != 0):
        raise RuntimeError(f"moderate Factor control changed: {control_lines}")
    active = descriptor(recovered, flash, "active")
    if baseline[0] != 0 or active[0] == 0 or active[1] != baseline[1] + 1:
        raise RuntimeError(f"FlowEVO OS allocation differs: {baseline}, {active}")
    image = (run / "attempt-0.bin").read_bytes()
    archive = int(startup["archive_address"], 16)
    if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
        raise RuntimeError("OOM run changed the XIP executable")
    quit_state = guest(run, "oom-recovery-quit", flash, recovered,
                       "+r1c5 +r1c4 wait=150 -r1c4 -r1c5", 350_000_000)
    marker = int.from_bytes(dump_state(quit_state, flash, 0x2009c7bc,
                                       0x2009c7c0, run / "oom-recovery-marker.bin"),
                            "little")
    released = descriptor(quit_state, flash, "released")
    if marker != 0x52535452 or released != baseline:
        raise RuntimeError(f"native Quit did not release FlowEVO RAM: {released}")
    home = guest(run, "oom-recovery-home", flash, quit_state,
                 "r1c4", 200_000_000)
    reopened = guest(run, "oom-recovery-reopen", flash, home,
                     "down down down right right enter wait=300", 350_000_000)
    slot = int.from_bytes(dump_state(reopened, flash, 0x200a75e0, 0x200a75e4,
                                     run / "oom-recovery-slot.bin"), "little")
    with Image.open(run / "archive-xip-oom-recovery-reopen.png") as screen:
        pixels = hashlib.sha256(screen.convert("RGB").tobytes()).hexdigest()
    if slot != 0x00674390 or pixels != SMARTPAD_SHA256:
        raise RuntimeError("usual SmartPad did not reopen after OOM")
    report = {"firmware_version": "7.1.0.4421", "diagnostic_only": True,
              "physical_hardware_tested": False,
              "image_sha256": hashlib.sha256(image).hexdigest(),
              "heap_bytes": startup["heap_bytes"], "headroom_bytes": 60000,
              "factor_result": oom_lines, "pressure_signal": counters,
              "subsequent_result": recovered_lines,
              "factor30_control_result": control_lines,
              "factor30_pressure_signals": 0,
              "os_allocation_baseline": list(baseline),
              "os_allocation_active": list(active),
              "os_allocation_released": list(released),
              "normal_quit_marker": f"0x{marker:08x}",
              "usual_smartpad_restored": True, "guest_reset_count": 0}
    (run / "oom-recovery-verify.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
