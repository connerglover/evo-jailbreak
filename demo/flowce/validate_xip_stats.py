"""Replay FlowCE v2.4's statistics screen through the Evo guest keypad."""

from __future__ import annotations

import argparse
import hashlib
import json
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

DATA_SCREEN = "c68790b54a16d2f2ecc25f7c6d570a46311e1e956bd83b76b44fd786fe76ecde"
SUMMARY_SCREEN = "7f608dec392a6b886695bcb9299bf712650e2b1f77bb97bd9ab0d199990cf350"
PAIRS_SCREEN = "ec4eb11db1e25b35181da89bae2b6bebce6f3af3e85abdad4c2dec58bf33568b"
FIT_SCREEN = "d69419269b505f9c40e5f6d0f8bf11d333c12b393d723e43ee9feb482e539cab"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not all(startup.get(key) for key in ("xip_scan_trial", "owned_work_trial",
                                                "xip_reloc_trial")):
        raise RuntimeError("requires OS-owned XIP scanner guest run")
    flash = run / "stats-verify.flash"
    shutil.copyfile(run / "main-direct-third.flash", flash)
    source_state = run / "main-direct-third.state"
    data = guest(run, "stats-data", flash, source_state,
                 "graph wait=300 down down down down enter wait=500", 700_000_000)
    filled = guest(run, "stats-four", flash, data,
                   "1 enter wait=300 2 enter wait=300 3 enter wait=300 4 enter wait=500",
                   900_000_000)
    summary = guest(run, "stats-x-summary", flash, filled,
                    "yequ wait=500", 700_000_000)
    paired = guest(run, "stats-pairs", flash, filled,
                   "up up up up right 3 enter wait=200 5 enter wait=200 "
                   "7 enter wait=200 9 enter wait=500", 900_000_000)
    fit_menu = guest(run, "stats-fit-menu", flash, paired,
                     "zoom wait=300", 700_000_000)
    linear = guest(run, "stats-linear", flash, fit_menu,
                   "enter wait=500", 800_000_000)
    digests = {}
    for label, expected in (("stats-four", DATA_SCREEN),
                            ("stats-x-summary", SUMMARY_SCREEN),
                            ("stats-pairs", PAIRS_SCREEN),
                            ("stats-linear", FIT_SCREEN)):
        screenshot = run / f"archive-xip-{label}.png"
        actual = hashlib.sha256(screenshot.read_bytes()).hexdigest()
        if actual != expected:
            raise RuntimeError(f"{label} differs from pinned statistics screen: {actual}")
        digests[label] = actual
    nm = subprocess.run(["arm-none-eabi-nm", str(run / "attempt-0.elf")],
                        check=True, capture_output=True, text=True).stdout
    match = re.search(r"^([0-9a-f]+) [A-Za-z] evo_diagnostic_missing_calls$", nm, re.M)
    if not match:
        raise RuntimeError("missing placeholder-service counter")
    address = (int(startup["actual_data_base"], 16) + int(match[1], 16) -
               int(startup["linked_data_base"], 16))

    def missing(state: pathlib.Path, label: str) -> int:
        raw = dump_state(state, flash, address, address + 4,
                         run / f"stats-{label}-missing.bin")
        return struct.unpack("<I", raw)[0]

    before, after_summary = missing(source_state, "before"), missing(summary, "summary")
    after_fit = missing(linear, "fit")
    if len({before, after_summary, after_fit}) != 1:
        raise RuntimeError(f"statistics used placeholder service: {before}, {after_summary}, {after_fit}")
    image = (run / "attempt-0.bin").read_bytes()
    archive = int(startup["archive_address"], 16)
    if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
        raise RuntimeError("statistics trial changed the XIP executable")
    values = [1, 2, 3, 4]
    reference = {"n": len(values), "mean": statistics.mean(values),
                 "sum": sum(values), "median": statistics.median(values),
                 "q1": statistics.median(values[:2]),
                 "q3": statistics.median(values[2:]),
                 "sample_sd": statistics.stdev(values),
                 "population_sd": statistics.pstdev(values)}
    regression = statistics.linear_regression(values, [3, 5, 7, 9])
    if regression.slope != 2 or regression.intercept != 1:
        raise RuntimeError("independent linear regression reference changed")
    report = {"diagnostic_only": True, "os_version": "7.1.0.4421",
              "values": values, "host_reference": reference,
              "linear_fit": {"x": values, "y": [3, 5, 7, 9],
                             "slope": regression.slope,
                             "intercept": regression.intercept,
                             "r_squared": statistics.correlation(values, [3, 5, 7, 9])**2},
              "screen_sha256": digests,
              "placeholder_calls_before": before,
              "placeholder_calls_after_summary": after_summary,
              "placeholder_calls_after_fit": after_fit,
              "xip_image_unchanged": True,
              "physical_hardware": "untested"}
    (run / "stats-summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
