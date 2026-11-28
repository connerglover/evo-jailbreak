"""Check FlowCE's function and editor chord codes in the Evo guest."""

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
    for name in ("evo_input_last_code", "evo_input_returns", "shift", "alpha", "alpha_lock"):
        match = re.search(rf"^([0-9a-f]+) [A-Za-z] {name}$", nm, re.M)
        if not match:
            raise RuntimeError(f"missing guest symbol {name}")
        symbols[name] = actual + int(match[1], 16) - linked

    base_flash = run / "main-direct-third.flash"
    base_state = run / "main-direct-third.state"

    def read(state: pathlib.Path, flash: pathlib.Path, name: str, label: str) -> int:
        size = 1 if name in ("shift", "alpha", "alpha_lock") else 4
        address = symbols[name]
        raw = dump_state(state, flash, address, address + size,
                         run / f"key-chord-{label}-{name}.bin")
        return struct.unpack("<B" if size == 1 else "<I", raw)[0]

    before = read(base_state, base_flash, "evo_input_returns", "before")
    # FlowCE's alpha F-key bank is distinct from the ordinary and 2nd banks.
    # The two editor chords follow pinned k_csdk.c on the standard CE build.
    cases = (
        ("alpha-f11", "alpha wait=300 yequ wait=300", 30919),
        ("alpha-f12", "alpha wait=300 window wait=300", 30920),
        ("alpha-f13", "alpha wait=300 zoom wait=300", 30921),
        ("alpha-f14", "alpha wait=300 trace wait=300", 30922),
        ("alpha-f15", "alpha wait=300 graph wait=300", 30923),
        ("second-template", "2nd wait=300 xton wait=300", 31100),
        ("second-prgm", "2nd wait=300 prgm wait=300", 30923),
    )
    observations = []
    for label, keys, expected in cases:
        flash = run / f"key-chord-{label}.flash"
        shutil.copyfile(base_flash, flash)
        state = guest(run, f"key-chord-{label}", flash, base_state, keys, 300_000_000)
        values = {name: read(state, flash, name, label) for name in symbols}
        if (values["evo_input_last_code"] != expected or
                values["evo_input_returns"] != before + 2 or
                tuple(values[name] for name in ("shift", "alpha", "alpha_lock")) != (0, 0, 0)):
            raise RuntimeError(f"{label}: expected {expected}, two returns and reset modifiers; "
                               f"got {values}")
        observations.append({"chord": label, "code": expected,
                             "returns": values["evo_input_returns"]})
    report = {"diagnostic_only": True, "os_version": "7.1.0.4421",
              "image_sha256": hashlib.sha256((run / "attempt-0.bin").read_bytes()).hexdigest(),
              "source": "pinned FlowCE v2.4 k_csdk.c and Evo keypad matrix",
              "observations": observations, "physical_hardware": "untested"}
    (run / "key-chord-summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
