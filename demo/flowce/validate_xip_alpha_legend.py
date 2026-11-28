"""Replay every Evo Alpha legend through native FlowCE input."""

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


LETTERS = (
    ("A", "math"), ("B", "frac"), ("C", "prgm"), ("D", "power"),
    ("E", "sin"), ("F", "cos"), ("G", "tan"), ("H", "div"),
    ("I", "square"), ("J", "comma"), ("K", "lparen"), ("L", "rparen"),
    ("M", "mul"), ("N", "log"), ("O", "7"), ("P", "8"),
    ("Q", "9"), ("R", "sub"), ("S", "ln"), ("T", "4"),
    ("U", "5"), ("V", "6"), ("W", "add"), ("X", "sto"),
    ("Y", "1"), ("Z", "2"),
)
SPECIAL = (("theta", "3", 0xCE), ("space", "0", 32),
           ("colon", "decpnt", ord(":")), ("question", "chs", ord("?")),
           ("quote", "toggle", ord('"')))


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
    addresses = {}
    for name in ("evo_input_last_code", "evo_input_returns", "shift", "alpha", "alpha_lock"):
        match = re.search(rf"^([0-9a-f]+) [A-Za-z] {name}$", nm, re.M)
        if not match:
            raise RuntimeError(f"missing guest symbol {name}")
        addresses[name] = actual + int(match[1], 16) - linked

    base_flash = run / "main-direct-third.flash"
    base_state = run / "main-direct-third.state"

    def read(state: pathlib.Path, flash: pathlib.Path, name: str, label: str) -> int:
        size = 1 if name in ("shift", "alpha", "alpha_lock") else 4
        address = addresses[name]
        raw = dump_state(state, flash, address, address + size,
                         run / f"alpha-legend-{label}-{name}.bin")
        return struct.unpack("<B" if size == 1 else "<I", raw)[0]

    baseline = read(base_state, base_flash, "evo_input_returns", "baseline")
    observations = []
    for label, key, expected in [(letter, key, ord(letter.lower())) for letter, key in LETTERS] + \
            list(SPECIAL):
        flash = run / f"alpha-legend-{label}.flash"
        shutil.copyfile(base_flash, flash)
        state = guest(run, f"alpha-legend-{label}", flash, base_state,
                      f"alpha wait=300 {key} wait=300", 300_000_000)
        values = {name: read(state, flash, name, label) for name in addresses}
        if (values["evo_input_last_code"] != expected or
                values["evo_input_returns"] != baseline + 2 or
                tuple(values[name] for name in ("shift", "alpha", "alpha_lock")) != (0, 0, 0)):
            raise RuntimeError(f"Alpha+{key} expected {expected}, two returns and reset "
                               f"modifiers; got {values}")
        observations.append({"legend": label, "physical_key": key, "code": expected})
    report = {"diagnostic_only": True, "os_version": "7.1.0.4421",
              "image_sha256": hashlib.sha256((run / "attempt-0.bin").read_bytes()).hexdigest(),
              "letters_checked": len(LETTERS), "special_checked": len(SPECIAL),
              "observations": observations, "physical_hardware": "untested"}
    (run / "alpha-legend-summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
