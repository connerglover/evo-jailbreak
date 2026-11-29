"""Replay normal, inverse-normal, and binomial screens in the callback image."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import pathlib
import shutil
import statistics
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.audit_main_memory import dump_state
from demo.flowce.probe_main_session_archive import records as session_records
from demo.flowce.validate_xip_archive_session import guest
from demo.flowce.validate_xip_on_irq import symbol

REFERENCE_SCREENS = {
    "normal": "7bf615bb1fceff7bad7c5915e4c52ed421e57dcb61478b5744f819e08804c399",
    "inverse": "0b2353c5128e6b9cba717a719668220c52638c118a1aff7a45b267e7cd6abb02",
    "binomial": "21637b9c07cb6afe929f1a62f781021db3c26ca370840faaa20a3907bf662cb3",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    callback = json.loads((run / "callback-fiber-summary.json").read_text())
    if not (startup.get("callback_fiber_trial") and
            callback.get("callback_graph_quit_saved")):
        raise RuntimeError("requires validated owned callback image")
    work = run / "callback-probability"
    work.mkdir(exist_ok=True)
    flash = work / "probability.flash"
    shutil.copyfile(run / "before-smartpad.flash", flash)
    source = run / "startup-progress-0.state"
    image = (run / "attempt-0.bin").read_bytes()
    archive = int(startup["archive_address"], 16)
    data_delta = (int(startup["actual_data_base"], 16) -
                  int(startup["linked_data_base"], 16))
    missing_address = symbol(run / "attempt-0.elf", "evo_diagnostic_missing_calls") + data_delta

    def word(state: pathlib.Path, address: int, name: str) -> int:
        raw = dump_state(state, flash, address, address + 4,
                         work / f"{name}.bin")
        return int.from_bytes(raw, "little")

    before = word(source, missing_address, "missing-before")
    normal = guest(work, "normal", flash, source,
                   "5 wait=300 graph wait=300 down down down down down enter wait=500",
                   900_000_000)
    inverse = guest(work, "inverse", flash, normal,
                    "zoom wait=500", 700_000_000)
    binomial = guest(work, "binomial", flash, normal,
                     "alpha yequ wait=300 down down down enter wait=500",
                     900_000_000)
    hashes = {label: hashlib.sha256(
        (work / f"archive-xip-{label}.png").read_bytes()).hexdigest()
        for label in REFERENCE_SCREENS}
    if hashes != REFERENCE_SCREENS:
        raise RuntimeError(f"callback probability screens changed: {hashes}")
    after = word(binomial, missing_address, "missing-after")
    if after != before:
        raise RuntimeError("probability path used an unresolved native service")
    normal_area = math.erf(1 / math.sqrt(2))
    inverse_x = statistics.NormalDist().inv_cdf(.95)
    binomial_area = sum(math.comb(10, k) for k in range(2, 6)) / 2**10
    if (abs(normal_area - .6827) > .00005 or
            abs(inverse_x - 1.645) > .0005 or
            abs(binomial_area - .6123) > .00005):
        raise RuntimeError("independent probability reference changed")
    quit_state = guest(work, "quit", flash, binomial,
                       "yequ wait=300", 400_000_000)
    if (word(quit_state, 0x2009c798, "quit-marker") != 0x71 or
            word(quit_state, 0x200a75e0, "quit-slot") != 0x00674390 or
            word(quit_state, 0x2009b21c, "quit-allocation") != 0 or
            not session_records(flash.read_bytes()) or
            flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image):
        raise RuntimeError("probability Quit, session save, or XIP image differed")
    report = {
        "firmware_version": "7.1.0.4421", "emulator_only": True,
        "native_image_sha256": hashlib.sha256(image).hexdigest(),
        "independent_reference": {
            "normal_minus1_to_1": normal_area,
            "inverse_normal_0_95": inverse_x,
            "binomial_n10_p_half_2_to_5": binomial_area,
        },
        "screen_sha256": hashes,
        "placeholder_service_calls_before": before,
        "placeholder_service_calls_after": after,
        "normal_quit_released_allocation_and_saved_session": True,
        "guest_resets_each_step": 0,
        "physical_hardware": "untested", "evidence_dir": str(run),
    }
    (run / "callback-probability-summary.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
