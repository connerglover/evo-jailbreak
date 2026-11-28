"""Replay FlowCE 2nd/alpha state through the Evo guest keypad."""

from __future__ import annotations

import argparse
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
    if not (startup["direct_poll"] and startup["owned_work_trial"]):
        raise RuntimeError("requires an OS-owned direct keypad guest run")
    linked = int(startup["linked_data_base"], 16)
    actual = int(startup["actual_data_base"], 16)
    nm = subprocess.run(["arm-none-eabi-nm", str(run / "attempt-0.elf")],
                        cwd=ROOT, check=True, capture_output=True, text=True).stdout
    symbols = {}
    for name in ("evo_input_last_code", "evo_input_returns", "shift", "alpha", "alpha_lock"):
        match = re.search(rf"^([0-9a-f]+) [A-Za-z] {name}$", nm, re.M)
        if not match:
            raise RuntimeError(f"missing guest symbol {name}")
        symbols[name] = actual + int(match[1], 16) - linked
    flash = run / "modifier-verify.flash"
    shutil.copyfile(run / "main-direct-third.flash", flash)
    state = run / "main-direct-third.state"
    observations = []
    # FlowCE's first ALPHA is lowercase; repeated ALPHA locks it; 2nd while
    # locked switches to uppercase. The letter positions are Evo's, not CE's.
    cases = (
        ("second", "2nd wait=300", 30006, (1, 0, 0)),
        ("asin", "sin wait=300", 0x91, (0, 0, 0)),
        ("alpha", "alpha wait=300", 30007, (0, 2, 0)),
        ("letter-e", "sin wait=300", ord("e"), (0, 0, 0)),
        ("alpha-again", "alpha wait=300", 30007, (0, 2, 0)),
        ("alpha-lock", "alpha wait=300", 30007, (0, 2, 2)),
        ("letter-a", "math wait=300", ord("a"), (0, 2, 2)),
        ("uppercase", "2nd wait=300", 30006, (0, 1, 2)),
        ("letter-e-upper", "sin wait=300", ord("E"), (0, 1, 2)),
        ("unlock", "alpha wait=300", 30007, (0, 0, 0)),
    )
    previous_returns = None
    for label, keys, expected_code, expected_state in cases:
        state = guest(run, f"modifier-{label}", flash, state, keys, 300_000_000)
        values = {}
        for name, address in symbols.items():
            size = 1 if name in ("shift", "alpha", "alpha_lock") else 4
            raw = dump_state(state, flash, address, address + size,
                             run / f"modifier-{label}-{name}.bin")
            values[name] = struct.unpack("<B" if size == 1 else "<I", raw)[0]
        got = tuple(values[name] for name in ("shift", "alpha", "alpha_lock"))
        if values["evo_input_last_code"] != expected_code or got != expected_state:
            raise RuntimeError(f"{label}: expected code {expected_code}, state "
                               f"{expected_state}; got {values}")
        if previous_returns is not None and values["evo_input_returns"] != previous_returns + 1:
            raise RuntimeError(f"{label}: key return count {values['evo_input_returns']}")
        previous_returns = values["evo_input_returns"]
        observations.append({"key": label, "code": expected_code,
                             "state": list(got), "returns": previous_returns})
    report = {"diagnostic_only": True, "os_version": "7.1.0.4421",
              "source": "pinned FlowCE v2.4 keyboard state and Evo OS keypad labels",
              "observations": observations, "physical_hardware": "untested"}
    (run / "modifier-summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
