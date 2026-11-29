"""Replay standard FlowCE F4 answer forms through the Evo callback shell."""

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
from demo.flowce.validate_xip_on_cancel import last_lines
from demo.flowce.validate_xip_on_irq import symbol


# Five baseline cycles match pinned v2.4 hostgiac-phase0 -k -F -p. The
# antiderivative check needs the original console input, which that host
# driver does not pass to answer_forms_input.
CASES = {
    "fraction": {
        "keys": "1 div 2", "expression": "(1)/(2)", "answer": "1/2",
        "forms": ("0.5",), "method": "decimal",
        "screens": ("5d31e69928a71500d6eb1cd9c7d05956faf09b5cbf489892d86ecf20ceaaea2a",),
    },
    "radical": {
        "keys": "2nd square 2 rparen", "expression": "sqrt(2)", "answer": "sqrt(2)",
        "forms": ("1.41421",), "method": "decimal",
        "screens": ("97ce23f55985ec61b40edf47493b84df050f710139c39e195982e82565672cf6",),
    },
    "polynomial": {
        "keys": "xton square sub 1", "expression": "x^(2)-1", "answer": "x^2-1",
        "forms": ("(x-1)*(x+1)",), "method": "factored",
        "screens": ("b5469a3c2ad0855e4e8165b8e9d8d1f7328626253349db3b2ffe40ecae6fb8bf",),
    },
    "completed_square": {
        "keys": "xton square add 4 mul xton add 5",
        "expression": "x^(2)+4*x+5", "answer": "x^2+4*x+5",
        "forms": ("(x+2)^2+1",), "method": "completed square",
        "screens": ("a0f881fe5858be2ec0369fd040dd0b6f86e031fbd429f0925b9e28c7fd197504",),
    },
    "trig": {
        "keys": "2 mul sin xton rparen mul cos xton rparen",
        "expression": "2*sin(x)*cos(x)", "answer": "2*sin(x)*cos(x)",
        "forms": ("sin(2*x)", "2*tan(x)/(tan(x)^2+1)"),
        "method": "trig combined, then in terms of tan",
        "screens": (
            "1bbbb90f107388a025c7212e68ed666db60a21303e334a53baf07e87decebb14",
            "317678215a5eadfc98340d9a1ee3d89a4123b6b0918c8ffac27182fe4f6d1a2e",
        ),
    },
    "antiderivative_check": {
        "keys": "xton window enter", "expression": "integrate(x,x)",
        "answer": "x^2/2", "forms": ("x",),
        "method": "d/dx: matches the integrand",
        "screens": ("55f1de5e8cb082976bba40aeb0707fb216462d15a09da942d799ab03bc3d1f11",),
    },
}


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    parser.add_argument("--no-publish", action="store_true",
                        help="keep evidence in run_dir without replacing committed reference files")
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    callback = json.loads((run / "callback-fiber-summary.json").read_text())
    image = run / "attempt-0.bin"
    image_hash = sha256(image)
    if (not startup.get("callback_fiber_trial") or
            not callback.get("callback_f1_factor_saved_on_quit") or
            callback.get("image_sha256") != image_hash):
        raise RuntimeError("requires the validated full callback image")
    elf = run / "attempt-0.elf"
    archive = int(startup["archive_address"], 16)
    data_delta = (int(startup["actual_data_base"], 16) -
                  int(startup["linked_data_base"], 16))
    code_delta = archive - int(startup["linked_address"], 16)
    data = lambda name: symbol(elf, name) + data_delta
    cycle_form = symbol(elf, "console_cycle_form") + code_delta
    work = run / "callback-answer-forms"
    work.mkdir(exist_ok=True)
    screenshots = ROOT / "docs/flowce/evidence"

    def word(flash: pathlib.Path, state: pathlib.Path,
             address: int, label: str) -> int:
        raw = dump_state(state, flash, address, address + 4,
                         work / f"{label}.bin")
        return int.from_bytes(raw, "little")

    results = {}
    for label, spec in CASES.items():
        flash = work / f"{label}.flash"
        shutil.copyfile(run / "before-smartpad.flash", flash)
        answer = guest(work, f"{label}-answer", flash,
                       run / "startup-progress-0.state",
                       f"5 wait=300 {spec['keys']} enter wait=600", 1_200_000_000)
        expected = [spec["expression"], spec["answer"]]
        if last_lines(work, answer, flash, data, f"{label}-answer") != expected:
            raise RuntimeError(f"{label}: original answer differs")
        missing = word(flash, answer, data("evo_diagnostic_missing_calls"),
                       f"{label}-missing-before")
        returns = word(flash, answer, data("evo_input_returns"),
                       f"{label}-returns-before")
        if label == "fraction":
            trace_flash = work / "trace.flash"
            shutil.copyfile(flash, trace_flash)
            trace = checked([str(CLI), "run", str(BUNDLE), "--flash-file",
                             str(trace_flash), "--load-state", str(answer),
                             "--keys", "trace wait=500", "--max-cycles", "900000000",
                             "--trace-range", f"{cycle_form:08x}..{cycle_form + 4:08x}"],
                            work / "native-cycle-form.log")
            if f"N {cycle_form:08x}:" not in trace:
                raise RuntimeError("original console_cycle_form was not traced")
        state = answer
        form_hashes = []
        for index, form in enumerate(spec["forms"], 1):
            state = guest(work, f"{label}-form-{index}", flash, state,
                          "trace wait=500", 900_000_000)
            lines = last_lines(work, state, flash, data, f"{label}-form-{index}")
            screen = work / f"archive-xip-{label}-form-{index}.png"
            form_hashes.append(sha256(screen))
            if (lines != [spec["expression"], form] or
                    form_hashes[-1] != spec["screens"][index - 1]):
                raise RuntimeError(f"{label}: form {index} differs: {lines}")
            if not args.no_publish and (index == 1 or label == "trig"):
                shutil.copyfile(screen, screenshots /
                                f"flowevo-callback-form-{label}-{index}.png")
        restored = guest(work, f"{label}-restored", flash, state,
                         "trace wait=500", 900_000_000)
        restored_lines = last_lines(work, restored, flash, data,
                                    f"{label}-restored")
        if restored_lines != expected:
            raise RuntimeError(f"{label}: F4 did not cycle back to original")
        if (word(flash, restored, data("evo_diagnostic_missing_calls"),
                 f"{label}-missing-after") != missing or
                word(flash, restored, data("evo_input_returns"),
                     f"{label}-returns-after") != returns + len(spec["forms"]) + 1):
            raise RuntimeError(f"{label}: key or unresolved-service count changed")
        quit_state = guest(work, f"{label}-quit", flash, restored,
                           "yequ wait=300", 400_000_000)
        records = session_records(flash.read_bytes())
        saved = ([row["text"] for row in parse_record(
            max(records, key=lambda item: item["generation"])["bytes"])["rows"]]
                 if records else [])
        if (saved[-2:] != expected or
                word(flash, quit_state, 0x200a75e0, f"{label}-slot") != 0x00674390 or
                word(flash, quit_state, 0x2009b21c, f"{label}-allocation") != 0 or
                flash.read_bytes()[archive + 16:archive + 16 + image.stat().st_size] !=
                image.read_bytes()):
            raise RuntimeError(f"{label}: Quit, session, or XIP image differs")
        results[label] = {
            "expression": spec["expression"], "original_answer": spec["answer"],
            "method": spec["method"], "form_answers": list(spec["forms"]),
            "form_screens_sha256": form_hashes,
            "returned_to_original": True, "saved_history": saved[-2:],
            "native_console_cycle_form_traced": label == "fraction",
            "placeholder_service_calls_before": missing,
            "placeholder_service_calls_after": missing,
            "guest_reset_count": 0, "normal_quit_restored_smartpad": True,
        }
        print(f"{label}: {spec['answer']} -> {', '.join(spec['forms'])} -> original",
              flush=True)
    summary = {
        "firmware_version": "7.1.0.4421", "emulator_only": True,
        "physical_hardware_tested": False, "native_image_sha256": image_hash,
        "native_console_cycle_form_address": f"0x{cycle_form:08x}",
        "cases": results, "all_cases_passed": True, "guest_reset_count": 0,
    }
    (work / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                        encoding="utf-8")
    if not args.no_publish:
        (ROOT / "demo/flowce/evidence/flowevo-callback-answer-forms.json").write_text(
            json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        shutil.copyfile(work / "native-cycle-form.log",
                        ROOT / "demo/flowce/evidence/flowevo-callback-form-native-trace.log")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
