"""Compare pinned FlowCE math cases through FlowEVO's real guest UI."""

from __future__ import annotations

import pathlib
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import argparse
import csv
import hashlib
import json
import shutil
import subprocess

from demo.flowce.audit_main_memory import ROOT, dump_state
from demo.flowce.validate_xip_archive_session import guest
from demo.flowce.validate_xip_on_cancel import last_lines
from demo.flowce.validate_xip_on_irq import symbol

CASES = {
    "factor2": {
        "reference": "factor(x^2-1)",
        "stages": (("input", "xton square sub 1 enter wait=300", 600_000_000),
                   ("menu", "yequ wait=300 down down enter wait=300", 300_000_000),
                   ("result", "enter wait=600", 600_000_000)),
        "console": ("factor(ans())", "(x-1)*(x+1)"),
        "screen_sha256": "8eaf09e29f71604c0ad3ed8d2d161c074d68b0298ca2f52a72c8771f6e16f330",
    },
    "diff3": {
        "reference": "diff(x^3,x)",
        "stages": (("input", "xton power 3 right enter wait=300", 600_000_000),
                   ("menu", "window right right enter wait=300", 300_000_000),
                   ("result", "enter wait=600", 600_000_000)),
        "console": ("diff(ans(),x)", "3*x^2"),
        "screen_sha256": "d8829872a8449ca79805b5ccfc871fcb1f32d2e5c0309e714eec37812d356b4e",
    },
    "intx": {
        "reference": "integrate(x,x)",
        "stages": (("input", "xton enter wait=300", 400_000_000),
                   ("menu", "window enter wait=300", 300_000_000),
                   ("result", "enter wait=600", 600_000_000)),
        "console": ("integrate(ans(),x)", "x^2/2"),
        "screen_sha256": "7d49239276b910246c6101859686812a8c05d9dd81d7d9e032cda4f25e5d1a06",
    },
    "intfrac": {
        "reference": "integrate(1/(x+1),x)",
        "stages": (("input", "1 div lparen xton add 1 rparen enter wait=300", 600_000_000),
                   ("menu", "window enter wait=300", 300_000_000),
                   ("result", "enter wait=600", 600_000_000)),
        "console": ("integrate(ans(),x)", "ln(abs(x+1))"),
        "screen_sha256": "1e4887b262f0cc49424ffb9ac4116613f6746e3bb07d822efd587d2bc06d9028",
    },
    "partfrac": {
        "reference": "partfrac(1/(x^2-1))",
        "stages": (("input", "1 div lparen xton square sub 1 rparen enter wait=300", 600_000_000),
                   ("menu", "yequ wait=300 down down down down down enter wait=300", 400_000_000),
                   ("result", "enter wait=600", 600_000_000)),
        "console": ("partfrac(ans())", "1/(2*(x-1))-1/(2*(x+1))"),
        "host_text_match": False,
        "screen_sha256": "5b0bed62c59d33575b40be832ac4f03d361337342a902e4a776e9976874b9473",
    },
    "solve": {
        "reference": "solve(x^2=2,x)",
        "stages": (("result", "xton square trace down down down enter 2 enter wait=300", 800_000_000),),
        "console": ("x^(2)=2", "x=-sqrt(2), x=sqrt(2)"),
        "host_text_match": False,
        "route_note": "Entering X^2=2 directly invokes the original equation solver",
        "screen_sha256": "0ec7fbd901bddcdd3a3cb92456c31aa40ff061134dbb32f7a3a3e3409d576d23",
    },
    "normal": {
        "reference": "normal((x^2-1)/(x-1))",
        "stages": (("result", "lparen xton square sub 1 rparen div lparen xton sub 1 rparen enter wait=500", 800_000_000),),
        "console": ("(x^(2)-1)/((x-1))", "x+1"),
        "route_note": "Raw rational evaluation; explicit normal() command not tested",
        "screen_sha256": "5e3a9afc149d6a699538ab465d398a1df9238454da47cdeed83fd58f28de6bd4",
    },
    "sinpi": {
        "reference": "sin(pi/2)",
        "stages": (("result", "sin trace enter div 2 right rparen enter wait=500", 800_000_000),),
        "console": ("sin((pi)/(2))", "1"),
        "screen_sha256": "10c6a34357b30e7666bb7c4e6bb82b68e9b6e37fc7d35c9f53694f5450889750",
    },
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    parser.add_argument("--observe", action="store_true",
                        help="record outputs for review before updating pinned expectations")
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("xip_scan_trial") and startup.get("owned_work_trial") and
            startup.get("direct_poll") and startup["heap_bytes"] >= 200000 and
            not startup.get("oom_trial")):
        raise RuntimeError("requires the validated owned XIP FlowEVO image")
    linked_data = int(startup["linked_data_base"], 16)
    actual_data = int(startup["actual_data_base"], 16)
    elf = run / "attempt-0.elf"

    def data(name: str) -> int:
        return actual_data + symbol(elf, name) - linked_data

    with (ROOT / "demo/flowce/phase0_math.tsv").open(newline="") as stream:
        host = {row["expression"]: row["upstream_host_output"]
                for row in csv.DictReader(stream, delimiter="\t")}
    source_state = run / "main-direct-third.state"
    source_flash = run / "main-direct-third.flash"
    missing_address = data("evo_diagnostic_missing_calls")

    def missing_calls(state: pathlib.Path, flash: pathlib.Path, label: str) -> int:
        raw = dump_state(state, flash, missing_address, missing_address + 4,
                         run / f"core-{label}-missing.bin")
        return int.from_bytes(raw, "little")

    baseline_missing = missing_calls(source_state, source_flash, "before")
    image = (run / "attempt-0.bin").read_bytes()
    archive = int(startup["archive_address"], 16)
    cases = {}
    final_flash = final_state = None
    for name, spec in CASES.items():
        flash = run / f"core-{name}.flash"
        shutil.copyfile(source_flash, flash)
        state = source_state
        for stage, keys, cycles in spec["stages"]:
            state = guest(run, f"core-{name}-{stage}", flash, state, keys, cycles)
        lines = last_lines(run, state, flash, data, f"core-{name}")
        if not args.observe and tuple(lines) != spec["console"]:
            raise RuntimeError(f"{name} guest result differs: {lines}")
        reference = host[spec["reference"]]
        text_match = lines[1].lower() == reference.lower()
        if not args.observe and text_match != spec.get("host_text_match", True):
            raise RuntimeError(f"{name} host text comparison changed: "
                               f"{lines[1]} / {reference}")
        screenshot = run / f"archive-xip-core-{name}-result.png"
        screen_sha = hashlib.sha256(screenshot.read_bytes()).hexdigest()
        if not args.observe and screen_sha != spec["screen_sha256"]:
            raise RuntimeError(f"{name} UI differs from reviewed screen: {screen_sha}")
        raw_flash = flash.read_bytes()
        if raw_flash[archive + 16:archive + 16 + len(image)] != image:
            raise RuntimeError(f"{name} changed the Archive image")
        missing = missing_calls(state, flash, name)
        if missing != baseline_missing:
            raise RuntimeError(f"{name} called placeholder service: "
                               f"{baseline_missing} -> {missing}")
        cases[name] = {"reference_expression": spec["reference"],
                       "reference_output": reference,
                       "guest_console": lines,
                       "host_text_match": text_match,
                       "route_note": spec.get("route_note", "original FlowCE menu or key route"),
                       "guest_screen_sha256": screen_sha,
                       "placeholder_calls_before": baseline_missing,
                       "placeholder_calls_after": missing,
                       "guest_reset_count": 0}
        final_flash, final_state = flash, state
    assert final_flash is not None and final_state is not None
    subprocess.run([sys.executable, str(pathlib.Path(__file__).with_name(
        "probe_main_quit.py")), str(run), "--start-flash", str(final_flash),
        "--start-state", str(final_state)], cwd=ROOT, check=True,
        stdout=subprocess.DEVNULL)
    quit_result = json.loads((run / "quit-summary.json").read_text())
    if not (quit_result["upstream_quit_to_original_smartpad"] and
            quit_result["os_allocator_lifecycle"]["firmware_release_traced"] and
            quit_result["aircr_resets"] == 0):
        raise RuntimeError("core math run did not quit and release OS memory")
    report = {"firmware_version": "7.1.0.4421",
              "diagnostic_only": True,
              "observed_only": args.observe,
              "physical_hardware_tested": False,
              "image_sha256": hashlib.sha256(image).hexdigest(),
              "cases": cases,
              "integral_screen_adds_constant": True,
              "normal_quit_and_os_release": True}
    report_name = "core-math-observation.json" if args.observe else "core-math-parity.json"
    (run / report_name).write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
