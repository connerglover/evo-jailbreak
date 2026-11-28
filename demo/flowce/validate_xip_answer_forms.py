"""Replay Evo TRACE -> original FlowCE answer-form cycling in the guest."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state
from demo.flowce.validate_xip_archive_session import checked, guest
from demo.flowce.validate_xip_on_irq import symbol

SCREENS = {
    "exact": "520f15fd6669be8d3032584ab087192add2d56b3f13be9d4f0e1c81523bc559e",
    "decimal": "a7ee3b41aad3f1b4da47cffb87af313563eb2aaa76676a55c3dd671884bf9982",
}


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("xip_scan_trial") and startup.get("owned_work_trial") and
            startup.get("direct_poll") and startup["heap_bytes"] >= 200000 and
            not startup.get("oom_trial")):
        raise RuntimeError("requires the validated OS-owned XIP FlowEVO image")

    elf = run / "attempt-0.elf"
    linked_data = int(startup["linked_data_base"], 16)
    actual_data = int(startup["actual_data_base"], 16)
    flash = run / "answer-forms.flash"
    shutil.copyfile(run / "main-direct-third.flash", flash)
    source_state = run / "main-direct-third.state"
    exact_state = guest(run, "answer-forms-exact", flash, source_state,
                        "1 div 2 enter wait=300", 400_000_000)
    exact_screen = run / "archive-xip-answer-forms-exact.png"
    if sha256(exact_screen) != SCREENS["exact"]:
        raise RuntimeError("fraction answer differs from reviewed exact screen")

    linked_code = int(startup["linked_address"], 16)
    actual_code = int(startup["archive_address"], 16)
    cycle_form = symbol(elf, "console_cycle_form") + actual_code - linked_code
    trace_range = f"{cycle_form:08x}..{cycle_form + 0xb4:08x}"
    decimal_state = run / "answer-forms-decimal.state"
    decimal_screen = run / "answer-forms-decimal.png"
    log_path = run / "answer-forms-native-trace.log"
    log = checked([str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
                   "--load-state", str(exact_state), "--keys", "trace wait=300",
                   "--max-cycles", "400000000", "--trace-range", trace_range,
                   "--screenshot", str(decimal_screen), "--save-state",
                   str(decimal_state)], log_path)
    if sha256(decimal_screen) != SCREENS["decimal"]:
        raise RuntimeError("TRACE did not show the reviewed decimal answer")
    if f"{cycle_form:08x}:" not in log:
        raise RuntimeError("native console_cycle_form entry was not traced")

    def count(state: pathlib.Path, name: str, stage: str) -> int:
        address = actual_data + symbol(elf, name) - linked_data
        raw = dump_state(state, flash, address, address + 4,
                         run / f"answer-forms-{stage}-{name}.bin")
        return int.from_bytes(raw, "little")

    before = {name: count(exact_state, name, "exact") for name in
              ("evo_input_returns", "evo_input_unmapped",
               "evo_diagnostic_missing_calls")}
    after = {name: count(decimal_state, name, "decimal") for name in before}
    if (after["evo_input_returns"] != before["evo_input_returns"] + 1 or
            after["evo_input_unmapped"] != before["evo_input_unmapped"] or
            after["evo_diagnostic_missing_calls"] !=
            before["evo_diagnostic_missing_calls"]):
        raise RuntimeError(f"TRACE key/placeholder counters changed: {before} -> {after}")
    image = (run / "attempt-0.bin").read_bytes()
    archive = actual_code
    if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
        raise RuntimeError("answer-form trial changed the native Archive image")

    subprocess.run([sys.executable, str(pathlib.Path(__file__).with_name(
        "probe_main_quit.py")), str(run), "--start-flash", str(flash),
        "--start-state", str(decimal_state)], cwd=ROOT, check=True,
        stdout=subprocess.DEVNULL)
    quit_result = json.loads((run / "quit-summary.json").read_text())
    if not (quit_result["upstream_quit_to_original_smartpad"] and
            quit_result["os_allocator_lifecycle"]["firmware_release_traced"] and
            quit_result["aircr_resets"] == 0):
        raise RuntimeError("answer-form trial did not quit and release OS RAM")

    report = {"firmware_version": "7.1.0.4421",
              "diagnostic_only": True,
              "physical_hardware_tested": False,
              "physical_key": "TRACE",
              "upstream_key": "KEY_CTRL_F4",
              "input": "1/2",
              "screens": {"exact_fraction": SCREENS["exact"],
                          "decimal_0_5": SCREENS["decimal"]},
              "native_console_cycle_form_entry": f"0x{cycle_form:08x}",
              "native_entry_traced": True,
              "input_counters_before": before,
              "input_counters_after": after,
              "guest_reset_count": 0,
              "normal_quit_and_os_release": True,
              "image_sha256": hashlib.sha256(image).hexdigest()}
    (run / "answer-forms.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
