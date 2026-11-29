"""Replay edited FlowCE probability fields and tail modes through SmartPad."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import pathlib
import re
import shutil
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import scipy
from scipy import stats

from demo.flowce.audit_main_memory import ROOT, dump_state
from demo.flowce.probe_main_session_archive import records as session_records
from demo.flowce.validate_xip_archive_session import guest
from demo.flowce.validate_xip_on_irq import symbol

DISPLAY = {
    "normal_recovered_sigma": "P(-1<=X<=1)=0.3829",
    "normal_interval": "P(1<=X<=4)=0.3781",
    "normal_left": "P(X<=4)=0.7475",
    "normal_right": "P(X>=1)=0.6306",
    "normal_inverse_left": "x=6.935",
    "normal_inverse_right": "x=-2.935",
    "normal_inverse_middle": "-3.88<=X<=7.88",
    "binomial_interval": "P(3<=X<=7)=0.7377",
    "binomial_left": "P(X<=7)=0.9905",
    "binomial_right": "P(X>=3)=0.7472",
    "binomial_equal": "P(X=3)=0.2397",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    callback = json.loads((run / "callback-fiber-summary.json").read_text())
    image = (run / "attempt-0.bin").read_bytes()
    image_hash = hashlib.sha256(image).hexdigest()
    if (not startup.get("callback_fiber_trial") or
            not callback.get("callback_graph_quit_saved") or
            callback.get("image_sha256") != image_hash):
        raise RuntimeError("requires the validated full callback image")

    work = run / "callback-probability-parameters"
    work.mkdir(exist_ok=True)
    delta = (int(startup["actual_data_base"], 16) -
             int(startup["linked_data_base"], 16))
    elf = run / "attempt-0.elf"
    result_at = symbol(elf, "_ZL4pres") + delta
    error_at = symbol(elf, "_ZL4emsg") + delta
    missing_at = symbol(elf, "evo_diagnostic_missing_calls") + delta
    archive = int(startup["archive_address"], 16)
    cases: dict[str, dict] = {}

    def raw(flash: pathlib.Path, state: pathlib.Path,
            address: int, length: int, label: str) -> bytes:
        return dump_state(state, flash, address, address + length,
                          work / f"{label}.bin")

    def word(flash: pathlib.Path, state: pathlib.Path,
             address: int, label: str) -> int:
        return int.from_bytes(raw(flash, state, address, 4, label), "little")

    def result(flash: pathlib.Path, state: pathlib.Path, label: str) -> str:
        return raw(flash, state, result_at, 64, f"{label}-result").split(
            b"\0", 1)[0].decode("latin1")

    def check(flash: pathlib.Path, state: pathlib.Path, label: str,
              reference: tuple[float, ...], tolerance: float) -> None:
        displayed = result(flash, state, label)
        expected = DISPLAY[label]
        if displayed != expected:
            raise RuntimeError(f"{label}: displayed {displayed!r}, expected {expected!r}")
        if label == "normal_inverse_middle":
            measured = tuple(float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", displayed))
        else:
            measured = (float(displayed.rsplit("=", 1)[1]),)
        if len(measured) != len(reference) or any(
                not math.isclose(a, b, rel_tol=0, abs_tol=tolerance)
                for a, b in zip(measured, reference)):
            raise RuntimeError(f"{label}: displayed {measured}, SciPy {reference}")
        cases[label] = {
            "display": displayed,
            "display_values": measured,
            "independent_scipy_values": reference,
            "screenshot_sha256": hashlib.sha256(
                (work / f"archive-xip-{label}.png").read_bytes()).hexdigest(),
        }

    def finish(flash: pathlib.Path, state: pathlib.Path, label: str) -> None:
        quit_state = guest(work, f"{label}-quit", flash, state,
                           "yequ wait=300", 400_000_000)
        if (word(flash, quit_state, 0x2009c798, f"{label}-quit-marker") != 0x71 or
                word(flash, quit_state, 0x200a75e0, f"{label}-quit-slot") != 0x00674390 or
                word(flash, quit_state, 0x2009b21c, f"{label}-quit-allocation") != 0 or
                not session_records(flash.read_bytes()) or
                flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image):
            raise RuntimeError(f"{label}: Quit did not save, release RAM and restore SmartPad")

    source = run / "startup-progress-0.state"
    before_missing = word(run / "before-smartpad.flash", source,
                          missing_at, "missing-before")
    normal_flash = work / "normal.flash"
    shutil.copyfile(run / "before-smartpad.flash", normal_flash)
    normal = guest(work, "normal_base", normal_flash, source,
                   "5 wait=300 graph wait=300 down down down down down enter wait=500",
                   900_000_000)

    invalid = guest(work, "normal_invalid_sigma", normal_flash, normal,
                    "down 0 enter wait=500", 700_000_000)
    error_pointer = word(normal_flash, invalid, error_at, "invalid-sigma-error-pointer")
    error_message = raw(normal_flash, invalid, error_pointer, 32,
                        "invalid-sigma-error").split(b"\0", 1)[0].decode("latin1")
    if (error_message != "More than 0" or
            result(normal_flash, invalid, "invalid-sigma") != "P(-1<=X<=1)=0.6827"):
        raise RuntimeError(f"invalid sigma was accepted or misreported: {error_message!r}")
    recovered = guest(work, "normal_recovered_sigma", normal_flash, invalid,
                      "del 2 enter wait=500", 700_000_000)
    check(normal_flash, recovered, "normal_recovered_sigma",
          (stats.norm.cdf(1, scale=2) - stats.norm.cdf(-1, scale=2),), 6e-5)

    edited = guest(work, "normal_interval", normal_flash, normal,
                   "2 down 3 down 1 down 4 enter wait=500", 900_000_000)
    check(normal_flash, edited, "normal_interval",
          (stats.norm.cdf(4, loc=2, scale=3) -
           stats.norm.cdf(1, loc=2, scale=3),), 6e-5)
    state = edited
    normal_modes = (
        ("normal_left", "window",
         (stats.norm.cdf(4, loc=2, scale=3),), 6e-5),
        ("normal_right", "window",
         (stats.norm.sf(1, loc=2, scale=3),), 6e-5),
        ("normal_inverse_left", "zoom",
         (stats.norm.ppf(.95, loc=2, scale=3),), 6e-4),
        ("normal_inverse_right", "window",
         (stats.norm.isf(.95, loc=2, scale=3),), 6e-4),
        ("normal_inverse_middle", "window",
         (stats.norm.ppf(.025, loc=2, scale=3),
          stats.norm.ppf(.975, loc=2, scale=3)), 6e-3),
    )
    for label, keys, reference, tolerance in normal_modes:
        state = guest(work, label, normal_flash, state,
                      f"{keys} wait=500", 700_000_000)
        check(normal_flash, state, label, reference, tolerance)
    finish(normal_flash, state, "normal")

    bin_flash = work / "binomial.flash"
    shutil.copyfile(run / "before-smartpad.flash", bin_flash)
    base = guest(work, "binomial_base", bin_flash, source,
                 "5 wait=300 graph wait=300 down down down down down enter wait=500 "
                 "alpha yequ wait=300 down down down enter wait=500", 1_400_000_000)
    state = guest(work, "binomial_interval", bin_flash, base,
                  "1 2 down 0 decpnt 3 down 3 down 7 enter wait=600", 1_100_000_000)
    check(bin_flash, state, "binomial_interval",
          (stats.binom.cdf(7, 12, .3) - stats.binom.cdf(2, 12, .3),), 6e-5)
    bin_modes = (
        ("binomial_left", (stats.binom.cdf(7, 12, .3),)),
        ("binomial_right", (stats.binom.sf(2, 12, .3),)),
        ("binomial_equal", (stats.binom.pmf(3, 12, .3),)),
    )
    for label, reference in bin_modes:
        state = guest(work, label, bin_flash, state,
                      "window wait=500", 700_000_000)
        check(bin_flash, state, label, reference, 6e-5)
    after_missing = word(bin_flash, state, missing_at, "missing-after")
    if before_missing != after_missing:
        raise RuntimeError("edited probability path called an unresolved platform service")
    finish(bin_flash, state, "binomial")
    screenshots = ROOT / "docs/flowce/evidence"
    for label in ("normal_invalid_sigma", "normal_inverse_middle", "binomial_equal"):
        shutil.copyfile(work / f"archive-xip-{label}.png",
                        screenshots / f"flowevo-callback-probability-{label}.png")
    report = {
        "firmware_version": "7.1.0.4421",
        "emulator_only": True,
        "physical_hardware_tested": False,
        "native_image_sha256": image_hash,
        "scipy_version": scipy.__version__,
        "cases": cases,
        "invalid_sigma_message": error_message,
        "placeholder_service_calls_before": before_missing,
        "placeholder_service_calls_after": after_missing,
        "normal_and_binomial_quit_restored_smartpad": True,
        "guest_reset_count": 0,
    }
    (work / "summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (ROOT / "demo/flowce/evidence/flowevo-callback-probability-parameters.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"work_dir: {work}")


if __name__ == "__main__":
    main()
