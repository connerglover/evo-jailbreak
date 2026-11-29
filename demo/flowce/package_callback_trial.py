"""Package a validated FlowEVO callback-fiber image for a later hardware trial.

The selected Archive carrier must be the one whose guest flash contains the
exact tested native image at the address recorded by the startup run.
"""

from __future__ import annotations

import pathlib
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

import argparse
import hashlib
import json
import shutil

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from demo.flowce.validate_xip_math_scripts import (
    ADVANCED_CASES, APPLICATION_CASES, INTEGER_CASES, STANDARD_CASES,
)
from demo.flowce.validate_callback_multiline_script import CASES as MULTILINE_CASES
from demo.flowce.validate_callback_steps import (
    CASES as STEPS_CASES, REFERENCE_SCREEN_SHA256,
)
from demo.flowce.validate_callback_steps_methods import CASES as STEP_METHOD_CASES
from demo.flowce.validate_callback_answer_forms import CASES as ANSWER_FORM_CASES
from demo.flowce.validate_callback_editor_templates import CASES as EDITOR_TEMPLATE_CASES
from demo.flowce.validate_callback_application_cards import CASES as APPLICATION_CARDS
from demo.flowce.validate_callback_application_steps import (
    FIRST_PAGES as APPLICATION_STEP_PAGES, pixels as step_pixels,
    reference as step_reference,
)
from demo.flowce.validate_callback_application_bounds import (
    CASES as APPLICATION_BOUND_CASES, HOST_SHA256 as APPLICATION_HOST_SHA256,
)
from demo.flowce.validate_callback_application_errors import (
    BOUND_CASES as APPLICATION_ERROR_CASES,
)
from demo.flowce.validate_callback_stats import (
    REFERENCE_SCREENS as STATS_SCREENS, X_VALUES, Y_VALUES,
)
from demo.flowce.validate_callback_probability import (
    REFERENCE_SCREENS as PROBABILITY_SCREENS,
)
from demo.flowce.validate_callback_probability_suite import DISPLAY as PROBABILITY_SUITE_DISPLAY
from demo.flowce.validate_callback_probability_parameters import DISPLAY as PROBABILITY_PARAMETERS_DISPLAY
from demo.flowce.validate_callback_other_plots import REFERENCE as OTHER_PLOTS
from demo.flowce.validate_callback_field_conic import REFERENCE as FIELD_CONIC
from demo.flowce.validate_callback_ode_solution import PLOT_SHA256 as ODE_PLOT_SHA256
from demo.flowce.validate_callback_catalog import REFERENCE_SEARCH
from demo.flowce.validate_callback_shift_tokens import (
    CASES as SHIFT_CASES, Y1_PLOT_SHA256, ASIN_PLOT_SHA256,
    PI_PLOT_SHA256,
)
from demo.flowce.validate_os_shift_meanings import MEANINGS as OS_SHIFT_MEANINGS
from PIL import Image

FLASH_HEADER_BYTES = 16


def stable_catalog_hash(path: pathlib.Path) -> str:
    with Image.open(path) as screen:
        return hashlib.sha256(screen.convert("RGB").crop(
            (0, 28, 320, 218)).tobytes()).hexdigest()


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    parser.add_argument("--output", type=pathlib.Path,
                        default=ROOT / "deliver/FLOWCB")
    args = parser.parse_args()
    source = args.run_dir.resolve()
    output = args.output.resolve()
    startup = json.loads((source / "startup-summary.json").read_text())
    replay = json.loads((source / "callback-fiber-summary.json").read_text())
    script = json.loads((source / "callback-script-summary.json").read_text())
    required = ("callback_fiber_trial", "owned_pic_data_trial",
                "owned_work_trial", "xip_reloc_trial", "xip_scan_trial",
                "main1_traced")
    if not all(startup.get(key) for key in required):
        raise RuntimeError("source is not a tested owned callback-fiber build")
    if not all(replay.get(key) for key in (
            "guest_usb_delivery", "quit_flowce_main_returned",
            "quit_released_category0_allocation", "usual_smartpad_reopened",
            "fresh_boot_session_restored", "callback_calculation_passed",
            "callback_calculation_saved_on_quit", "callback_graph_quit_saved",
            "callback_graph_reopened_smartpad", "callback_alpha_yequ_f1_menu",
            "callback_menu_quit_saved", "callback_second_yequ_quit_saved",
            "callback_f1_factor_saved_on_quit")) or replay.get("guest_resets_each_step") != 0:
        raise RuntimeError("callback replay or fresh-boot session check did not pass")
    if (not all(script.get(key) for key in (
            "guest_usb_delivery", "archive_record_crc_valid",
            "native_do_run_traced", "normal_quit_returned",
            "script_result_retained_after_quit", "original_smartpad_slot_restored",
            "os_allocation_released")) or
            script.get("result_history") != ["5"] or
            script.get("guest_resets_each_step") != 0):
        raise RuntimeError("callback downloaded-script replay did not pass")
    image = source / "attempt-0.bin"
    expected_image = image.read_bytes()
    if sha256(image) != replay.get("image_sha256"):
        raise RuntimeError("tested image hash differs from replay record")
    on_enabled = bool(startup.get("on_trial"))
    if on_enabled:
        on_summary = json.loads((source / "callback-on-summary.json").read_text())
        on_integration = json.loads(
            (source / "callback-on-integration-summary.json").read_text())
        if (on_summary.get("image_sha256") != sha256(image) or
                on_summary.get("cancel_result") != "Interrupted" or
                on_summary.get("on_presses") != 1 or
                on_summary.get("on_consumed") != 1 or
                on_summary.get("original_on_callback_after_quit") != "0x0015f121" or
                not on_summary.get("session_saved_interrupted_result") or
                not on_summary.get("usual_smartpad_reopened") or
                on_summary.get("guest_resets_each_step") != 0 or
                on_integration.get("native_image_sha256") != sha256(image) or
                on_integration.get("step_method_cases") != len(STEP_METHOD_CASES) or
                on_integration.get("answer_form_cases") != len(ANSWER_FORM_CASES) or
                not on_integration.get("original_on_callback_restored") or
                on_integration.get("guest_reset_count") != 0):
            raise RuntimeError("ON-enabled image lacks matching cancellation integration")
    groups = {"standard": STANDARD_CASES, "integer": INTEGER_CASES,
              "advanced": ADVANCED_CASES, "applications": APPLICATION_CASES}
    for group, group_cases in groups.items():
        summary_name = ("callback-math-scripts-summary.json" if group == "standard"
                        else f"callback-math-scripts-{group}-summary.json")
        corpus = json.loads((source / summary_name).read_text())
        expected_cases = {label: (expression, host)
                          for label, expression, host in group_cases}
        cases = corpus.get("cases", {})
        if (corpus.get("case_subset") is not None or
                not corpus.get("all_cases_passed") or
                not corpus.get("native_do_run_traced") or
                not corpus.get("guest_usb_delivery") or
                corpus.get("native_image_sha256") != sha256(image) or
                (group != "standard" and corpus.get("case_group") != group) or
                set(cases) != set(expected_cases)):
            raise RuntimeError(f"callback {group} script corpus did not pass")
        for label, (expression, host) in expected_cases.items():
            case = cases[label]
            exact, separator, approximate = host.partition("  ~ ")
            if (case.get("script") != expression or
                    case.get("pinned_host_result") != host or
                    case.get("guest_result", "").lower() != exact.lower() or
                    case.get("guest_approximate") !=
                    (approximate if separator else None) or
                    case.get("native_file_reads", 0) < 1 or
                    not case.get("session_result_retained") or
                    case.get("guest_resets") != 0):
                raise RuntimeError(f"callback {group} case {label} did not pass")
    multiline = json.loads((source / "callback-multiline-summary.json").read_text())
    if (not multiline.get("all_cases_passed") or
            not multiline.get("native_do_run_traced") or
            multiline.get("native_image_sha256") != sha256(image) or
            set(multiline.get("cases", {})) != {label for label, _, _ in MULTILINE_CASES}):
        raise RuntimeError("callback multiline script replay did not pass")
    for label, script_bytes, expected in MULTILINE_CASES:
        case = multiline["cases"][label]
        if (case.get("script_hex") != script_bytes.hex() or
                expected not in case.get("console", [""])[-1] or
                case.get("native_file_reads", 0) < 1 or
                not case.get("usual_smartpad_restored") or
                case.get("guest_resets") != 0 or
                case.get("saved_answer") !=
                ("2" if label == "missing-separators" else "2, 3, 5") or
                (label == "missing-separators" and
                 case.get("recovery_console") != ["1+1", "2"])):
            raise RuntimeError(f"callback multiline case {label} did not pass")
    theme = json.loads((source / "callback-theme-summary.json").read_text())
    theme_states = (
        ("night_saved", 1, 1, 1, [8, 8, 16]),
        ("paper_saved", 2, 2, 2, [247, 231, 173]),
        ("fresh_boot_paper_restored_after_manual_reinstall", 2, 2, 0,
         [247, 231, 173]),
        ("crc_fallback_to_night_after_manual_reinstall", 1, 1, 0,
         [8, 8, 16]),
    )
    if (theme.get("native_image_sha256") != sha256(image) or
            not theme.get("normal_quit_released_allocation") or
            theme.get("guest_resets_each_step") != 0):
        raise RuntimeError("callback theme Archive replay did not pass")
    for name, index, generation, saves, color in theme_states:
        state = theme.get(name, {})
        if (state.get("theme_index") != index or
                state.get("archive_generation") != generation or
                state.get("save_calls") != saves or
                state.get("save_failures") != 0 or
                state.get("background_rgb") != color or
                (saves == 0 and state.get("load_calls") != 1)):
            raise RuntimeError(f"callback theme state {name} did not pass")
    steps = json.loads((source / "callback-steps-summary.json").read_text())
    if (steps.get("native_image_sha256") != sha256(image) or
            not steps.get("all_cases_passed") or
            set(steps.get("cases", {})) != {label for label, _, _ in STEPS_CASES}):
        raise RuntimeError("callback derivative and integral steps did not pass")
    for label, _, expected in STEPS_CASES:
        case = steps["cases"][label]
        if (case.get("answer") != expected or
                case.get("saved_answer") != expected or
                not case.get("native_focus_steps_traced") or
                not case.get("normal_quit_released_allocation") or
                case.get("guest_resets") != 0):
            raise RuntimeError(f"callback {label} steps did not pass")
        for (screen_case, stage), screen_hash in REFERENCE_SCREEN_SHA256.items():
            if (screen_case == label and
                    case.get("screens_sha256", {}).get(stage) != screen_hash):
                raise RuntimeError(f"callback {label} {stage} screen differs")
    step_methods = json.loads(
        (source / "callback-steps-methods/summary.json").read_text())
    method_cases = step_methods.get("cases", {})
    if (step_methods.get("native_image_sha256") != sha256(image) or
            not step_methods.get("all_cases_passed") or
            set(method_cases) != set(STEP_METHOD_CASES) or
            step_methods.get("guest_reset_count") != 0):
        raise RuntimeError("callback non-power-rule steps did not pass")
    for label, spec in STEP_METHOD_CASES.items():
        case = method_cases[label]
        page_hashes = case.get("step_screen_sha256", [])
        screens = [source / "callback-steps-methods" /
                   f"archive-xip-{label}-section-{i}.png"
                   for i in range(1, spec["sections"] + 1)]
        if (case.get("expression") != spec["expression"] or
                case.get("answer") != spec["answer"] or
                case.get("pinned_host_step_count") != spec["host_steps"] or
                case.get("pinned_host_first_method") != spec["first_method"] or
                case.get("native_step_sections") != spec["sections"] or
                len(page_hashes) != spec["sections"] or
                page_hashes[0] != spec["rule_screen"] or
                ("second_screen" in spec and
                 page_hashes[1] != spec["second_screen"]) or
                any(not screen.is_file() or sha256(screen) != screen_hash
                    for screen, screen_hash in zip(screens, page_hashes)) or
                case.get("placeholder_service_calls_before") !=
                case.get("placeholder_service_calls_after") or
                case.get("saved_history") !=
                [spec["expression"], spec["answer"]] or
                not case.get("normal_quit_restored_smartpad") or
                case.get("guest_reset_count") != 0):
            raise RuntimeError(f"callback steps method {label} differs")
    forms = json.loads((source / "callback-answer-forms/summary.json").read_text())
    form_cases = forms.get("cases", {})
    cycle_entry = forms.get("native_console_cycle_form_address", "")
    trace = (source / "callback-answer-forms/native-cycle-form.log").read_text()
    if (forms.get("native_image_sha256") != sha256(image) or
            not forms.get("all_cases_passed") or
            forms.get("guest_reset_count") != 0 or
            set(form_cases) != set(ANSWER_FORM_CASES) or
            not cycle_entry.startswith("0x") or
            f"N {cycle_entry[2:]}:" not in trace):
        raise RuntimeError("callback answer forms did not pass")
    for label, spec in ANSWER_FORM_CASES.items():
        case = form_cases[label]
        expected_history = [spec["expression"], spec["answer"]]
        hashes = case.get("form_screens_sha256", [])
        screens = [source / "callback-answer-forms" /
                   f"archive-xip-{label}-form-{i}.png"
                   for i in range(1, len(spec["forms"]) + 1)]
        if (case.get("expression") != spec["expression"] or
                case.get("original_answer") != spec["answer"] or
                case.get("method") != spec["method"] or
                case.get("form_answers") != list(spec["forms"]) or
                hashes != list(spec["screens"]) or
                any(not screen.is_file() or sha256(screen) != screen_hash
                    for screen, screen_hash in zip(screens, hashes)) or
                not case.get("returned_to_original") or
                case.get("saved_history") != expected_history or
                case.get("native_console_cycle_form_traced") != (label == "fraction") or
                case.get("placeholder_service_calls_before") !=
                case.get("placeholder_service_calls_after") or
                not case.get("normal_quit_restored_smartpad") or
                case.get("guest_reset_count") != 0):
            raise RuntimeError(f"callback answer form {label} differs")
    editor_templates = json.loads(
        (source / "callback-editor-templates/summary.json").read_text())
    editor_cases = editor_templates.get("cases", {})
    if (editor_templates.get("native_image_sha256") != sha256(image) or
            not editor_templates.get("all_cases_passed") or
            set(editor_cases) != set(EDITOR_TEMPLATE_CASES) or
            editor_templates.get("guest_reset_count") != 0):
        raise RuntimeError("callback math template replay did not pass")
    for label, spec in EDITOR_TEMPLATE_CASES.items():
        case = editor_cases[label]
        template_screen = (source / "callback-editor-templates" /
                           f"archive-xip-{label}-template.png")
        result_screen = (source / "callback-editor-templates" /
                         f"archive-xip-{label}-result.png")
        if (case.get("template") != spec["template"] or
                case.get("expression") != spec["expression"] or
                case.get("guest_answer") != spec["answer"] or
                case.get("pinned_host_flowce_answer") != spec["host"] or
                case.get("placeholder_service_calls_before") !=
                case.get("placeholder_service_calls_after") or
                not case.get("normal_quit_restored_smartpad") or
                case.get("guest_reset_count") != 0 or
                not template_screen.is_file() or
                not result_screen.is_file() or
                case.get("template_screen_sha256") != sha256(template_screen) or
                case.get("result_screen_sha256") != sha256(result_screen)):
            raise RuntimeError(f"callback math template {label} differs")
    applications = json.loads(
        (source / "callback-application-cards-summary.json").read_text())
    application_cases = applications.get("cases", {})
    if (applications.get("native_image_sha256") != sha256(image) or
            not applications.get("all_cases_passed") or
            set(application_cases) != {row[0] for row in APPLICATION_CARDS}):
        raise RuntimeError("callback calculus application cards did not pass")
    for label, _, _, expression, exact, decimal in APPLICATION_CARDS:
        case = application_cases[label]
        screen = (source / "callback-application-cards" /
                  f"archive-xip-{label}-result.png")
        if (case.get("native_form_input") != expression or
                not case.get("native_first_field", "").startswith("x") or
                case.get("exact_result") != exact or
                case.get("decimal_result") != decimal or
                case.get("saved_result") != exact or
                case.get("native_console_newline_traced") != (label == "area") or
                case.get("placeholder_service_calls_before") !=
                case.get("placeholder_service_calls_after") or
                not case.get("archive_image_unchanged") or
                not case.get("os_allocation_released") or
                not case.get("normal_quit_restored_smartpad") or
                case.get("guest_resets") != 0 or
                not screen.is_file() or
                case.get("exact_screen_sha256") != sha256(screen)):
            raise RuntimeError(f"callback application card {label} differs")
    application_steps = json.loads(
        (source / "callback-application-steps-summary.json").read_text())
    step_cases = application_steps.get("cases", {})
    if (application_steps.get("native_image_sha256") != sha256(image) or
            not application_steps.get("all_cases_passed") or
            set(step_cases) != set(APPLICATION_STEP_PAGES)):
        raise RuntimeError("callback calculus application steps did not pass")
    for label, (total, _) in APPLICATION_STEP_PAGES.items():
        case = step_cases[label]
        pages = case.get("pages", [])
        if (case.get("page_count") != total or len(pages) != total or
                case.get("native_focus_steps_traced") != (label == "area") or
                case.get("placeholder_service_calls_before") !=
                case.get("placeholder_service_calls_after") or
                not all(case.get(key) for key in (
                    "answer_restored", "normal_quit_restored_smartpad",
                    "archive_image_unchanged")) or
                case.get("saved_answer") != application_cases[label]["exact_result"] or
                case.get("guest_resets") != 0 or
                len({page.get("content_sha256") for page in pages}) != total):
            raise RuntimeError(f"callback application steps {label} differ")
        for index, page in enumerate(pages, 1):
            screenshot = (source / "callback-application-steps" /
                          f"archive-xip-{label}-page-{index}.png")
            ref = step_reference(label, index, total)
            if (page.get("index") != index or not screenshot.is_file() or
                    page.get("screenshot_sha256") != sha256(screenshot) or
                    page.get("content_sha256") != step_pixels(screenshot) or
                    page.get("matches_direct_reference") != bool(ref) or
                    (ref is not None and step_pixels(screenshot) != step_pixels(ref))):
                raise RuntimeError(f"callback {label} step page {index} differs")
    application_bounds = json.loads(
        (source / "callback-application-bounds-summary.json").read_text())
    bound_cases = application_bounds.get("cases", {})
    if (application_bounds.get("native_image_sha256") != sha256(image) or
            application_bounds.get("pinned_host_binary_sha256") !=
            APPLICATION_HOST_SHA256 or
            application_bounds.get("upper_field_offset") != 192 or
            not application_bounds.get("all_cases_passed") or
            set(bound_cases) != {row[0] for row in APPLICATION_BOUND_CASES}):
        raise RuntimeError("callback edited calculus bounds did not pass")
    for label, _, _, _, expression, exact, decimal, old in APPLICATION_BOUND_CASES:
        case = bound_cases[label]
        screen = (source / "callback-application-bounds" /
                  f"archive-xip-{label}-result.png")
        if (case.get("upper_bound_before_edit") != old or
                case.get("upper_bound_after_edit") != "2" or
                case.get("native_form_input") != expression or
                case.get("exact_result") != exact or
                case.get("decimal_result") != decimal or
                case.get("saved_result") != exact or
                case.get("placeholder_service_calls_before") !=
                case.get("placeholder_service_calls_after") or
                not case.get("normal_quit_restored_smartpad") or
                not case.get("archive_image_unchanged") or
                case.get("guest_resets") != 0 or
                not screen.is_file() or
                case.get("result_screen_sha256") != sha256(screen)):
            raise RuntimeError(f"callback edited bounds {label} differ")
    application_errors = json.loads(
        (source / "callback-application-errors-summary.json").read_text())
    error_cases = application_errors.get("cases", {})
    if (application_errors.get("native_image_sha256") != sha256(image) or
            application_errors.get("pinned_host_binary_sha256") !=
            APPLICATION_HOST_SHA256 or
            not application_errors.get("all_cases_passed") or
            set(error_cases) != {row[0] for row in APPLICATION_ERROR_CASES}):
        raise RuntimeError("callback calculus error recovery did not pass")
    for label, _, _, _, expression, exact, _, _ in APPLICATION_ERROR_CASES:
        case = error_cases[label]
        paired = label in ("area", "volume-discs", "volume-shells")
        screen = (source / "callback-application-errors" /
                  f"archive-xip-{label}-error.png")
        if (not case.get("missing_upper_bound") or
                case.get("error_text") != ("this one too, or neither"
                                           if paired else "fill this in first") or
                case.get("selected_field") != (3 if paired else 2) or
                case.get("history_rows_before_recovery") != 0 or
                case.get("recovered_expression") != expression or
                case.get("recovered_answer") != exact or
                case.get("saved_answer") != exact or
                case.get("placeholder_service_calls_before") !=
                case.get("placeholder_service_calls_after") or
                not case.get("normal_quit_restored_smartpad") or
                not case.get("archive_image_unchanged") or
                case.get("guest_resets") != 0 or
                not screen.is_file() or
                case.get("error_screen_sha256") != sha256(screen)):
            raise RuntimeError(f"callback application error {label} differs")
    stats = json.loads((source / "callback-stats-summary.json").read_text())
    if (stats.get("native_image_sha256") != sha256(image) or
            stats.get("input_lists") != {"L1": X_VALUES, "L2": Y_VALUES} or
            stats.get("independent_host_reference") != {
                "mean": 2.5, "median": 2.5, "q1": 1.5, "q3": 3.5,
                "slope": 2.0, "intercept": 1.0, "r_squared": 1.0,
            } or
            stats.get("initial_screens_sha256", {}).get("summary") !=
            STATS_SCREENS["summary"] or
            stats.get("initial_screens_sha256", {}).get("linear") !=
            STATS_SCREENS["linear"] or
            stats.get("restored_screens_sha256", {}).get("restored") !=
            STATS_SCREENS["restored"] or
            stats.get("restored_screens_sha256", {}).get("restored-fit") !=
            STATS_SCREENS["linear"] or
            stats.get("saved_giac_state_bytes", 0) < 98 or
            stats.get("placeholder_service_calls_before") !=
            stats.get("placeholder_service_calls_after") or
            not stats.get("fresh_boot_scanner_reinstalled") or
            not stats.get("normal_quit_released_allocation") or
            stats.get("guest_resets_each_step") != 0):
        raise RuntimeError("callback statistics persistence replay did not pass")
    probability = json.loads(
        (source / "callback-probability-summary.json").read_text())
    probability_reference = probability.get("independent_reference", {})
    if (probability.get("native_image_sha256") != sha256(image) or
            probability.get("screen_sha256") != PROBABILITY_SCREENS or
            abs(probability_reference.get("normal_minus1_to_1", 0) - .6827) > .00005 or
            abs(probability_reference.get("inverse_normal_0_95", 0) - 1.645) > .0005 or
            abs(probability_reference.get("binomial_n10_p_half_2_to_5", 0) - .6123) > .00005 or
            probability.get("placeholder_service_calls_before") !=
            probability.get("placeholder_service_calls_after") or
            not probability.get("normal_quit_released_allocation_and_saved_session") or
            probability.get("guest_resets_each_step") != 0):
        raise RuntimeError("callback probability replay did not pass")
    probability_suite = json.loads(
        (source / "callback-probability-suite-summary.json").read_text())
    suite_cases = probability_suite.get("cases", {})
    if (probability_suite.get("native_image_sha256") != sha256(image) or
            set(suite_cases) != set(PROBABILITY_SUITE_DISPLAY) or
            set(probability_suite.get("independent_scipy_values", {})) !=
            set(PROBABILITY_SUITE_DISPLAY) or
            probability_suite.get("placeholder_service_calls_before") !=
            probability_suite.get("placeholder_service_calls_after") or
            not probability_suite.get("nested_test_quit_restored_smartpad") or
            probability_suite.get("guest_reset_count") != 0):
        raise RuntimeError("full callback probability suite did not pass")
    for label, expected in PROBABILITY_SUITE_DISPLAY.items():
        screenshot = source / "callback-probability-suite" / f"archive-xip-{label}.png"
        case = suite_cases[label]
        if (case.get("result") != expected or not screenshot.is_file() or
                case.get("screenshot_sha256") != sha256(screenshot)):
            raise RuntimeError(f"callback probability {label} evidence differs")
    parameters = json.loads((source / "callback-probability-parameters/summary.json").read_text())
    parameter_cases = parameters.get("cases", {})
    if (parameters.get("native_image_sha256") != sha256(image) or
            set(parameter_cases) != set(PROBABILITY_PARAMETERS_DISPLAY) or
            parameters.get("invalid_sigma_message") != "More than 0" or
            parameters.get("placeholder_service_calls_before") !=
            parameters.get("placeholder_service_calls_after") or
            not parameters.get("normal_and_binomial_quit_restored_smartpad") or
            parameters.get("guest_reset_count") != 0):
        raise RuntimeError("edited callback probability replay did not pass")
    for label, expected in PROBABILITY_PARAMETERS_DISPLAY.items():
        screenshot = (source / "callback-probability-parameters" /
                      f"archive-xip-{label}.png")
        case = parameter_cases[label]
        if (case.get("display") != expected or not screenshot.is_file() or
                case.get("screenshot_sha256") != sha256(screenshot)):
            raise RuntimeError(f"edited callback probability {label} evidence differs")
    graph = json.loads(
        (source / "callback-graph-controls-summary.json").read_text())
    bounds = graph.get("view_x_bounds", [])
    zoom_bounds = graph.get("zoom_x_bounds", [])
    trace = graph.get("trace_x_before_after", [])
    if (graph.get("native_image_sha256") != sha256(image) or
            bounds != [-10.0, 10.0] or len(zoom_bounds) != 2 or
            len(trace) != 2 or graph.get("pan_x0", -10) <= -9.9 or
            not (zoom_bounds[0] > -10 and zoom_bounds[1] < 10 and
                 trace[1] > trace[0] + .01) or
            not graph.get("normal_quit_released_allocation") or
            graph.get("guest_resets_each_step") != 0):
        raise RuntimeError("callback graph controls replay did not pass")
    graph_tools = json.loads(
        (source / "callback-graph-tools-summary.json").read_text())
    if (graph_tools.get("native_image_sha256") != sha256(image) or
            not graph_tools.get("tangent_at_x0") or
            not graph_tools.get("local_minimum_at_x0") or
            graph_tools.get("area_bounds") != [0.0, 1.0] or
            graph_tools.get("derivative_curves") != [1, 2] or
            graph_tools.get("derivative_color_groups") != [1, 2] or
            graph_tools.get("red_plot_pixels") != [0, 441] or
            graph_tools.get("placeholder_service_calls_before_after") != [1, 1] or
            not graph_tools.get("normal_quit_released_allocation") or
            graph_tools.get("guest_resets_each_step") != 0):
        raise RuntimeError("callback graph tools replay did not pass")
    roots = json.loads(
        (source / "callback-graph-roots-summary.json").read_text())
    crossing = roots.get("two_curve_crossing", {})
    if (roots.get("native_image_sha256") != sha256(image) or
            roots.get("shifted_bracket_callback_tokens") != ["0xe412", "0xe413"] or
            roots.get("native_points") != [
                [-1.0, 0.0, 1, "(-1, 0)"],
                [0.0, -1.0, 10, "(0, -1)"],
                [1.0, 0.0, 1, "(1, 0)"]] or
            [roots.get("selected", {}).get(label, {}).get("trace_x")
             for label in ("zero-left", "minimum", "zero-right")] != [-1.0, 0.0, 1.0] or
            crossing.get("native_groups") != 2 or
            crossing.get("native_functions") != 2 or
            crossing.get("native_points") != [
                [0.0, 0.0, 35, 0, "(0, 0)"],
                [0.0, 0.0, 11, 1, "(0, 0)"],
                [1.0, 1.0, 32, 0, "(1, 1)"]] or
            crossing.get("selected_trace_x") != 1.0 or
            not crossing.get("normal_quit_released_allocation") or
            roots.get("placeholder_service_calls_before_after") != [1, 1] or
            not roots.get("normal_quit_released_allocation") or
            roots.get("guest_resets_each_step") != 0):
        raise RuntimeError("callback graph roots and crossing replay did not pass")
    graph_table = json.loads(
        (source / "callback-graph-table-summary.json").read_text())
    one = graph_table.get("one_curve", {})
    two = graph_table.get("two_curves", {})
    expected_one = [[str(x), str(x * x + 1)] for x in range(-4, 5)]
    expected_one_down = [[str(x), str(x * x + 1)] for x in range(0, 9)]
    expected_two = [[str(x), str(x), str(x * x)] for x in range(-4, 5)]
    expected_two_down = [[str(x), str(x), str(x * x)] for x in range(0, 9)]
    if (graph_table.get("native_image_sha256") != sha256(image) or
            one.get("columns") != ["x", "y"] or
            one.get("rows") != {"initial": expected_one,
                                "down": expected_one_down, "up": expected_one} or
            not one.get("normal_quit_released_allocation") or
            two.get("columns") != ["x", "y1", "y2"] or
            two.get("rows") != {"initial": expected_two,
                                "down": expected_two_down, "up": expected_two} or
            not two.get("normal_quit_released_allocation") or
            graph_table.get("placeholder_service_calls") != [1, 1, 1] or
            graph_table.get("guest_resets_each_step") != 0):
        raise RuntimeError("callback graph tables replay did not pass")
    other_plots = json.loads(
        (source / "callback-other-plots-summary.json").read_text())
    if (other_plots.get("native_image_sha256") != sha256(image) or
            other_plots.get("guest_resets_each_step") != 0 or
            set(other_plots.get("plots", {})) != set(OTHER_PLOTS)):
        raise RuntimeError("callback polar or parametric replay did not pass")
    for name, expected in OTHER_PLOTS.items():
        measured = other_plots["plots"][name]
        if (any(measured.get(key) != expected[key] for key in
                ("plot_sha256", "blue_pixels", "blue_box")) or
                (measured.get("graph_kind"), measured.get("curve_groups"),
                 measured.get("native_functions")) !=
                (expected["kind"], expected["groups"], expected["functions"]) or
                measured.get("placeholder_calls_before_after") != [1, 1] or
                not measured.get("normal_quit_released_allocation")):
            raise RuntimeError(f"callback {name} plot replay did not pass")
    field_conic = json.loads(
        (source / "callback-field-conic-summary.json").read_text())
    if (field_conic.get("native_image_sha256") != sha256(image) or
            field_conic.get("guest_resets_each_step") != 0 or
            field_conic.get("alpha_letter_probe") != {
                "smartpad_token": "0xe818", "flowce_code": 121,
                "unmapped_events": 0} or
            set(field_conic.get("cases", {})) != set(FIELD_CONIC)):
        raise RuntimeError("callback field or conic replay did not pass")
    for name, expected in FIELD_CONIC.items():
        measured = field_conic["cases"][name]
        if ((measured.get("graph_kind"), measured.get("native_functions"),
             measured.get("color_groups"), measured.get("field_segments")) !=
                (expected["kind"], expected["functions"], expected["groups"],
                 expected["segments"]) or
                measured.get("plot_sha256") != expected["plot_sha256"] or
                measured.get("placeholder_calls_before_after") != [1, 1] or
                not measured.get("normal_quit_released_allocation") or
                (name == "conic" and
                 (measured.get("blue_pixels") != expected["blue_pixels"] or
                  measured.get("blue_box") != expected["blue_box"]))):
            raise RuntimeError(f"callback {name} graph replay did not pass")
    ode = json.loads(
        (source / "callback-ode-solution-summary.json").read_text())
    ode_entry = ode.get("native_solve_ode_entry", "")
    ode_trace = source / "callback-ode-solution/native-solve-ode.log"
    if (ode.get("native_image_sha256") != sha256(image) or
            not ode.get("native_entry_traced") or
            not ode_entry.startswith("0x") or
            ode_entry[2:] + ":" not in ode_trace.read_text() or
            ode.get("graph_kind") != 3 or
            ode.get("field_segments") != 165 or
            ode.get("solutions_before_after") != [0, 1] or
            ode.get("initial_point") != [0.0, 0.0] or
            ode.get("plot_sha256") != ODE_PLOT_SHA256 or
            ode.get("placeholder_calls_before_after") != [1, 1] or
            not ode.get("normal_quit_released_allocation") or
            ode.get("guest_resets_each_step") != 0):
        raise RuntimeError("callback ODE solution replay did not pass")
    catalog = json.loads((source / "callback-catalog-summary.json").read_text())
    if (catalog.get("native_image_sha256") != sha256(image) or
            catalog.get("guest_catalog_token") != "0xe03d" or
            catalog.get("catalog_query") != "sin" or
            catalog.get("search_plot_sha256") != stable_catalog_hash(REFERENCE_SEARCH) or
            catalog.get("history") != ["sin(0)", "0"] or
            catalog.get("unmapped_tokens") != 0 or
            not catalog.get("normal_quit_released_allocation") or
            catalog.get("guest_resets_each_step") != 0):
        raise RuntimeError("callback Catalog search replay did not pass")
    shifted = json.loads((source / "callback-shift-tokens-summary.json").read_text())
    if (shifted.get("native_image_sha256") != sha256(image) or
            shifted.get("mapped_count") != len(SHIFT_CASES) or
            set(shifted.get("mapped_shift_chords", {})) != set(SHIFT_CASES) or
            shifted.get("y1_plot_sha256") != Y1_PLOT_SHA256 or
            shifted.get("inverse_sine_history") != ["asin(0)", "0"] or
            shifted.get("inverse_sine_plot_sha256") != ASIN_PLOT_SHA256 or
            shifted.get("pi_history") != ["sin((pi)/(2))", "1"] or
            shifted.get("pi_plot_sha256") != PI_PLOT_SHA256 or
            not shifted.get("normal_quit_released_allocation") or
            shifted.get("guest_resets_each_step") != 0):
        raise RuntimeError("callback shifted-key replay did not pass")
    for key, (token, _) in SHIFT_CASES.items():
        row = shifted["mapped_shift_chords"][key]
        if row.get("token") != f"0x{token:04x}" or row.get("unmapped") != 0:
            raise RuntimeError(f"callback shifted key {key} differs")
    os_shift = json.loads((source / "os-shift-meanings-summary.json").read_text())
    if (os_shift.get("firmware_version") != "7.1.0.4421" or
            not os_shift.get("native_os_editor") or
            os_shift.get("guest_resets_each_step") != 0 or
            set(os_shift.get("shifted_keys", {})) != set(OS_SHIFT_MEANINGS)):
        raise RuntimeError("stock Evo shifted-key reference did not pass")
    for key, (meaning, screen_hash) in OS_SHIFT_MEANINGS.items():
        row = os_shift["shifted_keys"][key]
        if (row.get("observed_ui") != meaning or
                row.get("screen_plot_sha256") != screen_hash):
            raise RuntimeError(f"stock Evo 2nd+{key} reference differs")
    archive_address = int(startup["archive_address"], 16)
    matches = []
    for carrier in source.glob("attempt-0-pad-*.8mp2"):
        guest_flash = carrier.with_suffix(".flash")
        if not guest_flash.is_file():
            continue
        flash = guest_flash.read_bytes()[FLASH_HEADER_BYTES:]
        if (flash.find(expected_image) == archive_address
                and flash.find(expected_image, archive_address + 1) < 0):
            matches.append(carrier)
    if len(matches) != 1:
        raise RuntimeError(f"expected one tested Archive carrier, found {len(matches)}")
    scanner = source / "XIPSCAN.py"
    if not scanner.is_file() or not 0 < (source / "payload.bin").stat().st_size <= 4096:
        raise RuntimeError("tested scanner or bounded native payload is missing")
    output.mkdir(parents=True, exist_ok=True)
    carrier_out = output / "GIACTXT.8mp2"
    scanner_out = output / "XIPSCAN.py"
    shutil.copyfile(matches[0], carrier_out)
    shutil.copyfile(scanner, scanner_out)
    manifest = {
        "firmware_version": "7.1.0.4421",
        "diagnostic_only": True,
        "physical_hardware_tested": False,
        "on_hook_enabled": on_enabled,
        "carrier": carrier_out.name,
        "carrier_sha256": sha256(carrier_out),
        "image_bytes": len(expected_image),
        "image_sha256": sha256(image),
        "archive_address_in_emulator": startup["archive_address"],
        "scanner": scanner_out.name,
        "scanner_sha256": sha256(scanner_out),
        "scanner_native_bytes": startup["scanner_native_bytes"],
        "emulator_replay": {
            "guest_usb_delivery": True,
            "saved_history": replay["quit_saved_history"],
            "calculation_history": replay["callback_calculation_history"],
            "calculation_saved_on_quit": True,
            "graph_quit_saved": True,
            "graph_history": replay["callback_graph_history"],
            "alpha_yequ_f1_menu": True,
            "second_yequ_quit_saved": True,
            "factor_history": replay["callback_f1_factor_history"],
            "downloaded_script_native_do_run_traced": True,
            "downloaded_script_result": script["result_history"],
            "standard_cas_script_cases": len(STANDARD_CASES),
            "standard_cas_script_results_retained": True,
            "callback_script_group_counts": {
                group: len(group_cases) for group, group_cases in groups.items()
            },
            "callback_script_total_cases": sum(map(len, groups.values())),
            "callback_multiline_cases": len(MULTILINE_CASES),
            "callback_script_error_recovered": True,
            "callback_theme_fresh_boot_restored_after_reinstall": True,
            "callback_theme_crc_fallback": True,
            "callback_steps_cases": len(STEPS_CASES),
            "callback_non_power_rule_steps_cases": len(STEP_METHOD_CASES),
            "callback_answer_form_cases": len(ANSWER_FORM_CASES),
            "callback_multifield_math_templates": len(EDITOR_TEMPLATE_CASES),
            "callback_application_cards": len(APPLICATION_CARDS),
            "callback_application_step_pages": sum(
                total for total, _ in APPLICATION_STEP_PAGES.values()),
            "callback_application_edited_bound_cases": len(APPLICATION_BOUND_CASES),
            "callback_application_error_recoveries": len(APPLICATION_ERROR_CASES),
            "callback_native_focus_steps_traced": True,
            "callback_statistics_fit_and_fresh_boot_restore": True,
            "callback_probability_cases": len(PROBABILITY_SUITE_DISPLAY),
            "callback_probability_edited_cases": len(PROBABILITY_PARAMETERS_DISPLAY),
            "callback_graph_pan_zoom_trace": True,
            "callback_graph_tangent_minimum_area_derivative": True,
            "callback_graph_roots_and_crossing": True,
            "callback_graph_one_and_two_curve_tables": True,
            "callback_polar_and_parametric_plots": True,
            "callback_slope_field_and_conic": True,
            "callback_ode_solution_native_traced": True,
            "callback_catalog_search_and_evaluate": True,
            "callback_shifted_keys_mapped": len(SHIFT_CASES),
            "stock_evo_shifted_keys_checked": len(OS_SHIFT_MEANINGS),
            "fresh_boot_session_restored": True,
            "guest_resets_each_step": 0,
            "on_cancellation_in_guest": on_enabled,
        },
        "physical_prerequisite": "CALLIFE owner report: 42 then conditional 95",
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
