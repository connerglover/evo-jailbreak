"""Replay five non-power-rule FlowCE step methods through SmartPad."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.audit_main_memory import ROOT, dump_state
from demo.flowce.probe_main_session import parse_record
from demo.flowce.probe_main_session_archive import records as session_records
from demo.flowce.validate_xip_archive_session import guest
from demo.flowce.validate_xip_on_cancel import last_lines
from demo.flowce.validate_xip_on_irq import symbol


# Frozen from pinned v2.4 hostgiac-phase0 -S; the guest has an extra answer
# section, and a few host steps share a section on the calculator screen.
CASES = {
    "sin_derivative": {
        "keys": "sin xton rparen window right right enter",
        "expression": "diff(sin(x),x)", "answer": "cos(x)",
        "host_steps": 1, "sections": 2, "first_method": "Known derivative",
        "rule_screen": "6ed2081cb3fdc997f1673a057daa3588361dace46afcef73b19d69a3cb94f29d",
    },
    "chain_derivative": {
        "keys": "sin xton square rparen window right right enter",
        "expression": "diff(sin(x^(2)),x)", "answer": "2*x*cos(x^2)",
        "host_steps": 3, "sections": 4, "first_method": "Chain rule",
        "rule_screen": "2e74860c24c3085dee0e4b5739f3f726f1d414f6b4a5ff8a43ef6b34616a18b9",
    },
    "product_derivative": {
        "keys": "xton mul sin xton rparen window right right enter",
        "expression": "diff(x*sin(x),x)", "answer": "x*cos(x)+sin(x)",
        "host_steps": 3, "sections": 4, "first_method": "Product rule",
        "rule_screen": "5c3e3abb6f79b10214e9102edb94204fbbc59421b2bac168bb350e1af8dc403d",
    },
    "sin_integral": {
        "keys": "sin xton rparen window enter",
        "expression": "integrate(sin(x),x)", "answer": "-cos(x)",
        "host_steps": 1, "sections": 2, "first_method": "Known integral",
        "rule_screen": "b7797c5a309ac4ae2d807ed29e15ad24ff3f6ea969ff171c9a191e6606cf6d49",
    },
    "substitution_integral": {
        "keys": "2 mul xton mul cos xton square rparen window enter",
        "expression": "integrate(2*x*cos(x^(2)),x)", "answer": "sin(x^2)",
        "host_steps": 6, "sections": 5, "first_method": "Constant multiple",
        "rule_screen": "194e659ed91bacbc54335fe034bac2f4a8306a44d3617a8197558fadc507f901",
        "second_screen": "8d57ec97ec06446d7374733f487237157a15873d819ebeb11e270e9514d768d3",
    },
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    parser.add_argument("--no-publish", action="store_true",
                        help="keep evidence in run_dir without replacing committed reference files")
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    callback = json.loads((run / "callback-fiber-summary.json").read_text())
    image = (run / "attempt-0.bin").read_bytes()
    image_hash = hashlib.sha256(image).hexdigest()
    if (not startup.get("callback_fiber_trial") or
            not callback.get("callback_f1_factor_saved_on_quit") or
            callback.get("image_sha256") != image_hash):
        raise RuntimeError("requires the validated full callback image")
    elf = run / "attempt-0.elf"
    delta = (int(startup["actual_data_base"], 16) -
             int(startup["linked_data_base"], 16))
    data = lambda name: symbol(elf, name) + delta
    sections_at = data("_ZL3SEC")
    missing_at = data("evo_diagnostic_missing_calls")
    archive = int(startup["archive_address"], 16)
    work = run / "callback-steps-methods"
    work.mkdir(exist_ok=True)

    def raw(flash: pathlib.Path, state: pathlib.Path,
            address: int, length: int, label: str) -> bytes:
        return dump_state(state, flash, address, address + length,
                          work / f"{label}.bin")

    def word(flash: pathlib.Path, state: pathlib.Path,
             address: int, label: str) -> int:
        return int.from_bytes(raw(flash, state, address, 4, label), "little")

    before_missing = word(run / "before-smartpad.flash",
                          run / "startup-progress-0.state", missing_at,
                          "missing-before")
    report = {}
    screenshots = ROOT / "docs/flowce/evidence"
    for label, spec in CASES.items():
        flash = work / f"{label}.flash"
        shutil.copyfile(run / "before-smartpad.flash", flash)
        entered = guest(work, f"{label}-entered", flash,
                        run / "startup-progress-0.state",
                        f"5 wait=300 {spec['keys']} wait=300", 1_000_000_000)
        answer = guest(work, f"{label}-answer", flash, entered,
                       "enter wait=600", 1_000_000_000)
        lines = last_lines(work, answer, flash, data, f"{label}-answer")
        if lines != [spec["expression"], spec["answer"]]:
            raise RuntimeError(f"{label}: calculator result differs: {lines!r}")
        state = guest(work, f"{label}-section-1", flash, answer,
                      "enter wait=700", 1_200_000_000)
        sections = word(flash, state, sections_at, f"{label}-sections")
        if sections != spec["sections"]:
            raise RuntimeError(f"{label}: native step sections {sections}")
        page_hashes = []
        for page in range(1, sections + 1):
            if page > 1:
                state = guest(work, f"{label}-section-{page}", flash, state,
                              "right wait=300", 500_000_000)
                if word(flash, state, sections_at,
                        f"{label}-sections-{page}") != sections:
                    raise RuntimeError(f"{label}: step page count changed")
            screen = work / f"archive-xip-{label}-section-{page}.png"
            page_hashes.append(hashlib.sha256(screen.read_bytes()).hexdigest())
        if (len(set(page_hashes)) != sections or
                page_hashes[0] != spec["rule_screen"] or
                ("second_screen" in spec and
                 page_hashes[1] != spec["second_screen"])):
            raise RuntimeError(f"{label}: step method or page content changed")
        returned = guest(work, f"{label}-returned", flash, state,
                         "enter wait=300", 400_000_000)
        if (last_lines(work, returned, flash, data, f"{label}-returned") != lines or
                word(flash, returned, 0x200a75e0,
                     f"{label}-active-slot") != 0x2009c7a0):
            raise RuntimeError(f"{label}: step viewer did not return to answer")
        missing = word(flash, returned, missing_at, f"{label}-missing-after")
        if missing != before_missing:
            raise RuntimeError(f"{label}: unresolved native service called")
        quit_state = guest(work, f"{label}-quit", flash, returned,
                           "yequ wait=300", 400_000_000)
        records = session_records(flash.read_bytes())
        saved_rows = ([row["text"] for row in parse_record(
            max(records, key=lambda item: item["generation"])["bytes"])["rows"]]
                      if records else [])
        if (word(flash, quit_state, 0x2009c798, f"{label}-quit-marker") != 0x71 or
                word(flash, quit_state, 0x200a75e0, f"{label}-quit-slot") != 0x00674390 or
                word(flash, quit_state, 0x2009b21c, f"{label}-quit-allocation") != 0 or
                saved_rows[-2:] != lines or
                flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image):
            raise RuntimeError(f"{label}: Quit, session, or XIP image differed")
        report[label] = {
            "expression": lines[0], "answer": lines[1],
            "pinned_host_step_count": spec["host_steps"],
            "pinned_host_first_method": spec["first_method"],
            "native_step_sections": sections,
            "step_screen_sha256": page_hashes,
            "placeholder_service_calls_before": before_missing,
            "placeholder_service_calls_after": missing,
            "normal_quit_restored_smartpad": True,
            "saved_history": saved_rows[-2:],
            "guest_reset_count": 0,
        }
        if not args.no_publish and label in ("chain_derivative", "product_derivative", "sin_integral"):
            shutil.copyfile(work / f"archive-xip-{label}-section-1.png",
                            screenshots / f"flowevo-callback-steps-{label}-rule.png")
        if not args.no_publish and label == "substitution_integral":
            for page in (1, 2, sections):
                shutil.copyfile(work / f"archive-xip-{label}-section-{page}.png",
                                screenshots / f"flowevo-callback-steps-{label}-section-{page}.png")
        print(f"{label}: {lines[1]}, {sections} sections", flush=True)
    summary = {
        "firmware_version": "7.1.0.4421", "emulator_only": True,
        "physical_hardware_tested": False,
        "native_image_sha256": image_hash,
        "host_reference": "pinned FlowCE v2.4 hostgiac-phase0 -S",
        "cases": report,
        "all_cases_passed": True,
        "guest_reset_count": 0,
    }
    (work / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    if not args.no_publish:
        (ROOT / "demo/flowce/evidence/flowevo-callback-steps-methods.json").write_text(
            json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print(f"work_dir: {work}")


if __name__ == "__main__":
    main()
