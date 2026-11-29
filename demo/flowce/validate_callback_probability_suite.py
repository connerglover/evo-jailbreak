"""Replay FlowCE's five distributions and four test cards in the callback image."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import pathlib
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

EVIDENCE = ROOT / "demo/flowce/evidence"
DISPLAY = {
    "normal": "P(-1<=X<=1)=0.6827",
    "t": "P(-1<=X<=1)=0.6591",
    "chi": "P(-1<=X<=1)=0.03743",
    "binomial": "P(2<=X<=5)=0.6123",
    "poisson": "P(2<=X<=5)=0.7169",
    "z_interval": "(0.4833,0.6767)",
    "z_test": "z=1.6,  p=0.1096",
    "t_interval": "(4.505,5.495)",
    "t_test": "t=1.667,  p=0.1086",
}


def independent_values() -> dict[str, tuple[float, ...]]:
    p_hat = 58 / 100
    z_critical = stats.norm.ppf(.975)
    z_se = math.sqrt(p_hat * (1 - p_hat) / 100)
    z_stat = (p_hat - .5) / math.sqrt(.5 * .5 / 100)
    t_critical = stats.t.ppf(.975, 24)
    t_stat = (5.4 - 5) / (1.2 / math.sqrt(25))
    return {
        "normal": (stats.norm.cdf(1) - stats.norm.cdf(-1),),
        "t": (stats.t.cdf(1, 10) - stats.t.cdf(-1, 10),),
        "chi": (stats.chi2.cdf(1, 5) - stats.chi2.cdf(-1, 5),),
        "binomial": (stats.binom.cdf(5, 10, .5) - stats.binom.cdf(1, 10, .5),),
        "poisson": (stats.poisson.cdf(5, 3) - stats.poisson.cdf(1, 3),),
        "z_interval": (p_hat - z_critical * z_se, p_hat + z_critical * z_se),
        "z_test": (z_stat, 2 * stats.norm.sf(abs(z_stat))),
        "t_interval": (5 - t_critical * 1.2 / 5, 5 + t_critical * 1.2 / 5),
        "t_test": (t_stat, 2 * stats.t.sf(abs(t_stat), 24)),
    }


def result_values(label: str, result: str) -> tuple[float, ...]:
    if label in ("normal", "t", "chi", "binomial", "poisson"):
        return (float(result.rsplit("=", 1)[1]),)
    if label.endswith("interval"):
        return tuple(float(part) for part in result.strip("()").split(","))
    return (float(result.split("=", 1)[1].split(",", 1)[0]),
            float(result.rsplit("=", 1)[1]))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    callback = json.loads((run / "callback-fiber-summary.json").read_text())
    if not startup.get("callback_fiber_trial") or not callback.get("callback_graph_quit_saved"):
        raise RuntimeError("requires a validated full callback image")
    image = (run / "attempt-0.bin").read_bytes()
    if callback.get("image_sha256") != hashlib.sha256(image).hexdigest():
        raise RuntimeError("callback validation belongs to another native image")
    work = run / "callback-probability-suite"
    work.mkdir(exist_ok=True)
    flash = work / "probability.flash"
    shutil.copyfile(run / "before-smartpad.flash", flash)
    delta = (int(startup["actual_data_base"], 16) -
             int(startup["linked_data_base"], 16))
    elf = run / "attempt-0.elf"
    result_address = symbol(elf, "_ZL4pres") + delta
    note_address = symbol(elf, "_ZL5pnote") + delta
    missing_address = symbol(elf, "evo_diagnostic_missing_calls") + delta

    def read_text(state: pathlib.Path, address: int, length: int, label: str) -> str:
        raw = dump_state(state, flash, address, address + length,
                         work / f"{label}.bin")
        return raw.split(b"\0", 1)[0].decode("latin1")

    source = run / "startup-progress-0.state"
    before_missing = int.from_bytes(dump_state(
        source, flash, missing_address, missing_address + 4,
        work / "missing-before.bin"), "little")
    normal = guest(work, "normal", flash, source,
                   "5 wait=300 graph wait=300 down down down down down enter wait=500",
                   900_000_000)
    cases = {}
    states = {}
    for index, label in enumerate(("normal", "t", "chi", "binomial", "poisson")):
        state = normal if index == 0 else guest(
            work, label, flash, normal,
            "alpha yequ wait=300 " + "down " * index + "enter wait=500",
            900_000_000)
        cases[label] = {
            "result": read_text(state, result_address, 64, f"{label}-result"),
            "note": read_text(state, note_address, 80, f"{label}-note"),
            "screenshot_sha256": hashlib.sha256(
                (work / f"archive-xip-{label}.png").read_bytes()).hexdigest(),
        }
        states[label] = state
    for index, label in enumerate(("z_interval", "z_test", "t_interval", "t_test")):
        state = guest(work, label, flash, normal,
                      "trace wait=300 " + "down " * index + "enter wait=500",
                      900_000_000)
        cases[label] = {
            "result": read_text(state, result_address, 64, f"{label}-result"),
            "note": read_text(state, note_address, 80, f"{label}-note"),
            "screenshot_sha256": hashlib.sha256(
                (work / f"archive-xip-{label}.png").read_bytes()).hexdigest(),
        }
        states[label] = state

    reference = independent_values()
    for label, case in cases.items():
        if case["result"] != DISPLAY[label]:
            raise RuntimeError(f"{label} display changed: {case['result']!r}")
        measured = result_values(label, case["result"])
        if len(measured) != len(reference[label]) or any(
                not math.isclose(actual, expected, rel_tol=.0008, abs_tol=.00006)
                for actual, expected in zip(measured, reference[label])):
            raise RuntimeError(f"{label} differs from independent calculation: "
                               f"{measured} vs {reference[label]}")
    after_missing = int.from_bytes(dump_state(
        states["t_test"], flash, missing_address, missing_address + 4,
        work / "missing-after.bin"), "little")
    if after_missing != before_missing:
        raise RuntimeError("test cards called an unresolved platform service")

    quit_state = guest(work, "quit-test", flash, states["t_test"],
                       "yequ wait=300", 400_000_000)

    def word(at: int, label: str) -> int:
        return int.from_bytes(dump_state(
            quit_state, flash, at, at + 4, work / f"{label}.bin"), "little")

    archive = int(startup["archive_address"], 16)
    if (word(0x2009c798, "quit-marker") != 0x71 or
            word(0x200a75e0, "quit-slot") != 0x00674390 or
            word(0x2009b21c, "quit-allocation") != 0 or
            not session_records(flash.read_bytes()) or
            flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image):
        raise RuntimeError("nested test Quit did not save, release memory and restore SmartPad")
    screenshots = ROOT / "docs/flowce/evidence"
    for label in ("chi", "poisson", "z_interval", "t_test"):
        shutil.copyfile(work / f"archive-xip-{label}.png",
                        screenshots / f"flowevo-callback-probability-{label}.png")
    report = {
        "firmware_version": "7.1.0.4421",
        "emulator_only": True,
        "physical_hardware_tested": False,
        "native_image_sha256": hashlib.sha256(image).hexdigest(),
        "scipy_version": scipy.__version__,
        "original_pinned_source_fault": "focus_bar_tabs(NULL,-1) in Tests card",
        "repair": "Evo overlay repaints the prepared probability tabs",
        "cases": cases,
        "independent_scipy_values": {key: list(values) for key, values in reference.items()},
        "placeholder_service_calls_before": before_missing,
        "placeholder_service_calls_after": after_missing,
        "nested_test_quit_restored_smartpad": True,
        "guest_reset_count": 0,
    }
    (run / "callback-probability-suite-summary.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (EVIDENCE / "flowevo-callback-probability-suite.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"work_dir: {work}")


if __name__ == "__main__":
    main()
