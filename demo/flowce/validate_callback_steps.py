"""Replay original derivative and integral step viewers in the callback image."""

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

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state
from demo.flowce.probe_main_session import parse_record
from demo.flowce.probe_main_session_archive import records as session_records
from demo.flowce.validate_xip_archive_session import checked, guest
from demo.flowce.validate_xip_on_irq import symbol

CASES = (
    ("derivative", "5 wait=300 xton square window right right enter wait=300",
     "2*x"),
    ("integral", "5 wait=300 xton square window enter wait=300", "x^3/3"),
)
REFERENCE_SCREEN_SHA256 = {
    ("derivative", "rule"): "385159ac3b2a79e278ce546af667968b2d990f1147a3ce7b47e2ae7f952921a9",
    ("integral", "final"): "93673e9913946fa7be693fc579538d80223f4cc3daf35f5619a548d8555669ea",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    callback = json.loads((run / "callback-fiber-summary.json").read_text())
    if not (startup.get("callback_fiber_trial") and
            callback.get("callback_f1_factor_saved_on_quit")):
        raise RuntimeError("requires validated owned callback image")
    elf = run / "attempt-0.elf"
    archive = int(startup["archive_address"], 16)
    image = (run / "attempt-0.bin").read_bytes()
    data_delta = (int(startup["actual_data_base"], 16) -
                  int(startup["linked_data_base"], 16))
    native_steps = symbol(elf, "_Z11focus_stepsPKcS0_") + archive - int(
        startup["linked_address"], 16)

    def data(name: str) -> int:
        return symbol(elf, name) + data_delta

    results = {}
    for label, entry_keys, expected in CASES:
        work = run / f"callback-steps-{label}"
        work.mkdir(exist_ok=True)
        flash = work / "verify.flash"
        shutil.copyfile(run / "before-smartpad.flash", flash)

        def word(state: pathlib.Path, at: int, name: str) -> int:
            raw = dump_state(state, flash, at, at + 4,
                             work / f"{name}.bin")
            return int.from_bytes(raw, "little")

        def last_row(state: pathlib.Path, name: str) -> str:
            count = word(state, data("Last_Line"), f"{name}-count")
            array = word(state, data("Line"), f"{name}-array")
            if not 1 <= count <= 64 or not 0x20000000 <= array < 0x20180000:
                raise RuntimeError(f"{label}: invalid history {count}, {array:#x}")
            pointer = word(state, array + 16 * (count - 1), f"{name}-pointer")
            if not 0x20000000 <= pointer < 0x20180000:
                raise RuntimeError(f"{label}: invalid history pointer {pointer:#x}")
            raw = dump_state(state, flash, pointer, pointer + 512,
                             work / f"{name}-row.bin")
            return raw.split(b"\0", 1)[0].decode("latin1")

        entered = guest(work, "entered", flash, run / "startup-progress-0.state",
                        entry_keys, 900_000_000)
        answer = guest(work, "answer", flash, entered,
                       "enter wait=500", 900_000_000)
        if last_row(answer, "answer") != expected:
            raise RuntimeError(f"{label}: unexpected native CAS answer")
        trace_flash = work / "trace.flash"
        shutil.copyfile(flash, trace_flash)
        trace = checked([str(CLI), "run", str(BUNDLE), "--flash-file",
                         str(trace_flash), "--load-state", str(answer),
                         "--keys", "enter wait=700", "--max-cycles", "1200000000",
                         "--trace-range", f"{native_steps:08x}..{native_steps + 4:08x}"],
                        work / "native-trace.log")
        if f"N {native_steps:08x}:" not in trace:
            raise RuntimeError(f"{label}: original focus_steps() was not traced")
        rule = guest(work, "rule", flash, answer,
                     "enter wait=700", 1_200_000_000)
        final = guest(work, "final", flash, rule,
                      "right wait=300", 400_000_000)
        returned = guest(work, "returned", flash, final,
                         "enter wait=300", 400_000_000)
        if (word(returned, 0x2009c7b8, "main-marker") != 0x4d41494e or
                word(returned, 0x200a75e0, "active-slot") != 0x2009c7a0 or
                last_row(returned, "returned") != expected):
            raise RuntimeError(f"{label}: steps did not return to callback answer")
        screen_hashes = {
            stage: hashlib.sha256(
                (work / f"archive-xip-{stage}.png").read_bytes()).hexdigest()
            for stage in ("answer", "rule", "final", "returned")
        }
        if len(set(screen_hashes.values())) != 4:
            raise RuntimeError(f"{label}: steps and answer screens did not differ")
        for (case, stage), expected_hash in REFERENCE_SCREEN_SHA256.items():
            if case == label and screen_hashes[stage] != expected_hash:
                raise RuntimeError(f"{label}: checked {stage} screenshot changed")
        quit_state = guest(work, "quit", flash, returned,
                           "yequ wait=300", 300_000_000)
        if (word(quit_state, 0x2009c798, "quit-marker") != 0x71 or
                word(quit_state, 0x200a75e0, "restored-slot") != 0x00674390 or
                word(quit_state, 0x2009b21c, "released-allocation") != 0):
            raise RuntimeError(f"{label}: Quit did not restore SmartPad")
        sessions = session_records(flash.read_bytes())
        saved = ([row["text"] for row in parse_record(
            max(sessions, key=lambda item: item["generation"])["bytes"])["rows"]]
                 if sessions else [])
        if (not saved or saved[-1] != expected or
                flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image):
            raise RuntimeError(f"{label}: answer not saved or XIP image changed")
        results[label] = {
            "answer": expected, "saved_answer": saved[-1],
            "native_focus_steps_traced": True,
            "screens_sha256": screen_hashes,
            "normal_quit_released_allocation": True,
            "guest_resets": 0,
        }
        print(f"{label}: {expected}", flush=True)
    report = {
        "firmware_version": "7.1.0.4421", "emulator_only": True,
        "native_image_sha256": hashlib.sha256(image).hexdigest(),
        "native_focus_steps_address": f"0x{native_steps:08x}",
        "cases": results, "all_cases_passed": len(results) == len(CASES),
        "physical_hardware": "untested", "evidence_dir": str(run),
    }
    (run / "callback-steps-summary.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
