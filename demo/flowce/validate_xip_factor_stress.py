"""Replay the FlowEVO x^99-1 Factor memory-pressure case in the emulator."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.validate_xip_archive_session import guest
from demo.flowce.validate_xip_on_cancel import last_lines
from demo.flowce.validate_xip_on_irq import symbol

EXPECTED = (
    "(X-1)*(X^2+X+1)*(X^6+X^3+1)*"
    "(X^10+X^9+X^8+X^7+X^6+X^5+X^4+X^3+X^2+X+1)*"
    "(X^20-X^19+X^17-X^16+X^14-X^13+X^11-X^10+X^9-X^7+X^6-X^4+X^3-X+1)*"
    "(X^60-X^57+X^51-X^48+X^42-X^39+X^33-X^30+X^27-X^21+X^18-X^12+X^9-X^3+1)"
).lower()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("owned_work_trial") and startup.get("xip_scan_trial") and
            startup.get("direct_poll")):
        raise RuntimeError("requires an owned XIP direct guest run")
    elf = run / "attempt-0.elf"
    actual_data = int(startup["actual_data_base"], 16)
    linked_data = int(startup["linked_data_base"], 16)

    def data(name: str) -> int:
        return actual_data + symbol(elf, name) - linked_data

    subprocess.run([sys.executable, str(pathlib.Path(__file__).with_name(
        "validate_pic_owned_data.py")), str(run)], check=True,
        stdout=subprocess.DEVNULL)
    flash = run / "stress-factor.flash"
    shutil.copyfile(run / "main-direct-third.flash", flash)
    polynomial = guest(run, "stress-polynomial", flash,
                       run / "main-direct-third.state",
                       "xton power 9 9 right sub 1 enter wait=300", 600_000_000)
    ready = guest(run, "stress-ready", flash, polynomial,
                  "yequ wait=300 down down enter wait=300", 300_000_000)
    result_state = guest(run, "stress-result", flash, ready,
                         "enter wait=600", 1_200_000_000)
    lines = last_lines(run, result_state, flash, data, "stress")
    if lines != ["factor(ans())", EXPECTED]:
        raise RuntimeError(f"factor stress result differs: {lines}")
    subprocess.run([sys.executable, str(pathlib.Path(__file__).with_name(
        "probe_main_quit.py")), str(run), "--start-flash", str(flash),
        "--start-state", str(result_state)], check=True,
        stdout=subprocess.DEVNULL)
    quit_result = json.loads((run / "quit-summary.json").read_text())
    if not (quit_result["upstream_quit_to_original_smartpad"] and
            quit_result["os_allocator_lifecycle"]["firmware_release_traced"] and
            quit_result["aircr_resets"] == 0):
        raise RuntimeError("factor stress Quit did not restore SmartPad and RAM")
    owned = json.loads((run / "pic-owned-verify.json").read_text())
    result = {
        "firmware_version": "7.1.0.4421",
        "diagnostic_only": True,
        "physical_hardware_tested": False,
        "heap_bytes": startup["heap_bytes"],
        "os_allocation_bytes": owned["os_allocation_bytes"],
        "image_sha256": hashlib.sha256((run / "attempt-0.bin").read_bytes()).hexdigest(),
        "input": "factor(x^99-1) through x^99-1, F1 algebra Factor",
        "console_result": lines[1],
        "normal_quit_and_os_release": True,
        "guest_reset_count": 0,
    }
    (run / "stress-factor-verify.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
