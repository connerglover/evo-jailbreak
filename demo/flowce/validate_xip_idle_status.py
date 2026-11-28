"""Check FlowCE's idle status callback during direct guest key waits."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import shutil
import struct
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.audit_main_memory import ROOT, dump_state
from demo.flowce.validate_xip_archive_session import guest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("direct_poll") and startup.get("owned_work_trial")):
        raise RuntimeError("requires an OS-owned direct keypad guest run")
    linked = int(startup["linked_data_base"], 16)
    actual = int(startup["actual_data_base"], 16)
    nm = subprocess.run(["arm-none-eabi-nm", str(run / "attempt-0.elf")],
                        cwd=ROOT, check=True, capture_output=True, text=True).stdout
    symbols = {}
    for name in ("evo_input_idle_calls", "evo_input_returns", "evo_input_last_code"):
        match = re.search(rf"^([0-9a-f]+) [A-Za-z] {name}$", nm, re.M)
        if not match:
            raise RuntimeError(f"missing guest symbol {name}")
        symbols[name] = actual + int(match[1], 16) - linked

    flash = run / "idle-status.flash"
    shutil.copyfile(run / "main-direct-third.flash", flash)
    base = run / "main-direct-third.state"

    def read(state: pathlib.Path, name: str, label: str) -> int:
        address = symbols[name]
        raw = dump_state(state, flash, address, address + 4,
                         run / f"idle-status-{label}-{name}.bin")
        return struct.unpack("<I", raw)[0]

    before_idle = read(base, "evo_input_idle_calls", "before")
    before_returns = read(base, "evo_input_returns", "before")
    waited = guest(run, "idle-status-wait", flash, base, "wait=7000", 1_000_000_000)
    after_idle = read(waited, "evo_input_idle_calls", "wait")
    after_returns = read(waited, "evo_input_returns", "wait")
    if after_idle <= before_idle or after_returns != before_returns:
        raise RuntimeError(f"idle status did not run without consuming a key: "
                           f"idle {before_idle}->{after_idle}, keys {before_returns}->{after_returns}")
    pressed = guest(run, "idle-status-key", flash, waited, "5 wait=300", 300_000_000)
    final_returns = read(pressed, "evo_input_returns", "key")
    final_code = read(pressed, "evo_input_last_code", "key")
    if final_returns != before_returns + 1 or final_code != ord("5"):
        raise RuntimeError(f"key after idle returned {final_code}, count {final_returns}")
    def word(state: pathlib.Path, address: int, label: str) -> int:
        raw = dump_state(state, flash, address, address + 4,
                         run / f"idle-status-{label}.bin")
        return struct.unpack("<I", raw)[0]

    active_handle_count = word(pressed, 0x2009b24c, "active-handles")
    # Quit writes an Archive session, so read the active state before the
    # guest mutates its flash copy and invalidates older save states.
    quit_state = guest(run, "idle-status-quit", flash, pressed,
                       "2nd wait=300 mode wait=300", 350_000_000)
    marker = word(quit_state, 0x2009c7bc, "restore-marker")
    slot = word(quit_state, 0x200a75e0, "smartpad-slot")
    released_handle_count = word(quit_state, 0x2009b24c, "released-handles")
    if (marker != 0x52535452 or slot != 0x00674390 or
            released_handle_count + 1 != active_handle_count):
        raise RuntimeError(f"ordinary Quit did not restore SmartPad and release RAM: "
                           f"marker={marker:#x}, slot={slot:#x}, handles="
                           f"{active_handle_count}->{released_handle_count}")
    report = {"diagnostic_only": True, "os_version": "7.1.0.4421",
              "image_sha256": hashlib.sha256((run / "attempt-0.bin").read_bytes()).hexdigest(),
              "idle_callbacks_before": before_idle, "idle_callbacks_after": after_idle,
              "key_returns_before": before_returns, "key_returns_after": final_returns,
              "key_after_idle": final_code, "ordinary_quit_restored_smartpad": True,
              "os_handle_count_before_quit": active_handle_count,
              "os_handle_count_after_quit": released_handle_count,
              "physical_hardware": "untested"}
    (run / "idle-status-summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
