"""Replay normal, inverse-normal, and binomial FlowEVO probability screens."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import pathlib
import re
import shutil
import statistics
import struct
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.audit_main_memory import dump_state
from demo.flowce.validate_xip_archive_session import guest

SCREENS = {
    "prob-normal": "241cbbb264cd2c922540ebd025bb195799a5e31364778568ab44753593165fbe",
    "prob-inverse": "102e0bbad56e3de42ad83c304eb87956ef3b9e0ab0c102bab9e9279ebb754768",
    "prob-binomial": "eb1ce21622515ebda8f11dba91f880cae4022dcc2845521adc6ebfd660f15025",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not all(startup.get(key) for key in ("xip_scan_trial", "owned_work_trial",
                                                "xip_reloc_trial")):
        raise RuntimeError("requires OS-owned XIP scanner guest run")
    flash = run / "prob-verify.flash"
    shutil.copyfile(run / "main-direct-third.flash", flash)
    source_state = run / "main-direct-third.state"
    normal = guest(run, "prob-normal", flash, source_state,
                   "graph wait=300 down down down down down enter wait=500",
                   800_000_000)
    inverse = guest(run, "prob-inverse", flash, normal,
                    "zoom wait=500", 700_000_000)
    binomial = guest(run, "prob-binomial", flash, normal,
                     "yequ wait=300 down down down enter wait=500", 900_000_000)
    for label, expected in SCREENS.items():
        actual = hashlib.sha256((run / f"archive-xip-{label}.png").read_bytes()).hexdigest()
        if actual != expected:
            raise RuntimeError(f"{label} differs from pinned probability fixture: {actual}")
    nm = subprocess.run(["arm-none-eabi-nm", str(run / "attempt-0.elf")],
                        check=True, capture_output=True, text=True).stdout
    match = re.search(r"^([0-9a-f]+) [A-Za-z] evo_diagnostic_missing_calls$", nm, re.M)
    if not match:
        raise RuntimeError("missing placeholder-service counter")
    address = (int(startup["actual_data_base"], 16) + int(match[1], 16) -
               int(startup["linked_data_base"], 16))

    def missing(state: pathlib.Path, label: str) -> int:
        raw = dump_state(state, flash, address, address + 4,
                         run / f"prob-{label}-missing.bin")
        return struct.unpack("<I", raw)[0]

    counts = {label: missing(state, label) for label, state in
              (("before", source_state), ("normal", normal),
               ("inverse", inverse), ("binomial", binomial))}
    if len(set(counts.values())) != 1:
        raise RuntimeError(f"probability used placeholder service: {counts}")
    image = (run / "attempt-0.bin").read_bytes()
    archive = int(startup["archive_address"], 16)
    if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
        raise RuntimeError("probability trial changed the XIP executable")
    normal_area = math.erf(1 / math.sqrt(2))
    inverse_x = statistics.NormalDist().inv_cdf(.95)
    binomial_area = sum(math.comb(10, k) for k in range(2, 6)) / 2**10
    if (abs(normal_area - .6827) > .00005 or
            abs(inverse_x - 1.645) > .0005 or
            abs(binomial_area - .6123) > .00005):
        raise RuntimeError("independent probability reference changed")
    report = {"diagnostic_only": True, "os_version": "7.1.0.4421",
              "host_reference": {"normal_minus1_to_1": normal_area,
                                 "normal_inverse_0_95": inverse_x,
                                 "binomial_10_half_2_to_5": binomial_area},
              "screen_sha256": SCREENS,
              "placeholder_calls": counts,
              "xip_image_unchanged": True,
              "physical_hardware": "untested"}
    (run / "probability-summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
