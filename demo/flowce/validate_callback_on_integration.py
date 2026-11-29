"""Require one ON-enabled full image to pass cancellation, steps, and forms."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.validate_callback_answer_forms import CASES as FORM_CASES
from demo.flowce.validate_callback_steps_methods import CASES as STEP_CASES


ROOT = pathlib.Path(__file__).resolve().parents[2]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    image_hash = hashlib.sha256((run / "attempt-0.bin").read_bytes()).hexdigest()
    startup = json.loads((run / "startup-summary.json").read_text())
    lifecycle = json.loads((run / "callback-fiber-summary.json").read_text())
    on = json.loads((run / "callback-on-summary.json").read_text())
    steps = json.loads((run / "callback-steps-methods/summary.json").read_text())
    forms = json.loads((run / "callback-answer-forms/summary.json").read_text())
    if (not startup.get("on_trial") or not startup.get("callback_fiber_trial") or
            not startup.get("owned_work_trial") or
            lifecycle.get("image_sha256") != image_hash or
            lifecycle.get("guest_resets_each_step") != 0 or
            not lifecycle.get("fresh_boot_session_restored") or
            on.get("image_sha256") != image_hash or
            on.get("cancel_result") != "Interrupted" or
            on.get("on_presses") != 1 or on.get("on_consumed") != 1 or
            on.get("original_on_callback_after_quit") != "0x0015f121" or
            not on.get("session_saved_interrupted_result") or
            not on.get("usual_smartpad_reopened") or
            on.get("guest_resets_each_step") != 0 or
            steps.get("native_image_sha256") != image_hash or
            not steps.get("all_cases_passed") or
            set(steps.get("cases", {})) != set(STEP_CASES) or
            steps.get("guest_reset_count") != 0 or
            forms.get("native_image_sha256") != image_hash or
            not forms.get("all_cases_passed") or
            set(forms.get("cases", {})) != set(FORM_CASES) or
            forms.get("guest_reset_count") != 0):
        raise RuntimeError("ON integration prerequisites or image identity differ")
    for label, spec in STEP_CASES.items():
        case = steps["cases"][label]
        if (case.get("answer") != spec["answer"] or
                case.get("native_step_sections") != spec["sections"] or
                case.get("step_screen_sha256", [None])[0] != spec["rule_screen"] or
                case.get("saved_history") != [spec["expression"], spec["answer"]] or
                not case.get("normal_quit_restored_smartpad")):
            raise RuntimeError(f"ON image steps differ for {label}")
    for label, spec in FORM_CASES.items():
        case = forms["cases"][label]
        if (case.get("form_answers") != list(spec["forms"]) or
                case.get("form_screens_sha256") != list(spec["screens"]) or
                case.get("saved_history") != [spec["expression"], spec["answer"]] or
                not case.get("returned_to_original") or
                not case.get("normal_quit_restored_smartpad")):
            raise RuntimeError(f"ON image forms differ for {label}")
    summary = {
        "firmware_version": "7.1.0.4421",
        "native_image_sha256": image_hash,
        "on_cancellation": "Interrupted during native factorization",
        "original_on_callback_restored": True,
        "step_method_cases": len(STEP_CASES),
        "answer_form_cases": len(FORM_CASES),
        "normal_quit_and_archive_history": True,
        "guest_reset_count": 0,
        "emulator_only": True,
        "physical_hardware_tested": False,
    }
    output = json.dumps(summary, indent=2) + "\n"
    (run / "callback-on-integration-summary.json").write_text(output, encoding="utf-8")
    (ROOT / "demo/flowce/evidence/flowevo-callback-on-integration.json").write_text(
        output, encoding="utf-8")
    print(output, end="")


if __name__ == "__main__":
    main()
