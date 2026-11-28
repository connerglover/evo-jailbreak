"""Verify original FlowCE expression templates through Evo guest keys."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.audit_main_memory import ROOT, dump_state
from demo.flowce.validate_xip_archive_session import guest
from demo.flowce.validate_xip_on_cancel import last_lines
from demo.flowce.validate_xip_on_irq import symbol


CASES = {
    "root-two": {
        "keys": "2nd square 2 right enter wait=500",
        "console": ["sqrt(2)", "sqrt(2)"],
        "screen_sha256": "b8b9fb46b7583d37b236376f19cb9eb2a0ab4d883a9575f9a4cb3bef542359f9",
    },
    "power-plus": {
        "keys": "2 power 3 right add 1 enter wait=500",
        "console": ["2^(3)+1", "9"],
        "screen_sha256": "e60720ee6d91edaaa61ec03a75b0b6f6fe590fbf2302992e95e3fcddeed1fef0",
    },
    "fraction-sum": {
        "keys": "1 div 2 right add 1 enter wait=500",
        "console": ["(1)/(2)+1", "3/2"],
        "screen_sha256": "d196dd188f0d415a47d420ce8341a5b8b60fc1be84815dc0f1415f37d044d140",
    },
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("owned_work_trial") and startup.get("xip_scan_trial")
            and startup.get("direct_poll") and startup.get("heap_bytes", 0) >= 200000):
        raise RuntimeError("requires the OS-owned native FlowEVO guest run")
    if not (run / "pic-owned-verify.json").is_file():
        raise RuntimeError("run validate_pic_owned_data.py on this image first")
    actual_data = int(startup["actual_data_base"], 16)
    linked_data = int(startup["linked_data_base"], 16)
    elf = run / "attempt-0.elf"

    def data(name: str) -> int:
        return actual_data + symbol(elf, name) - linked_data

    missing_address = data("evo_diagnostic_missing_calls")

    def missing_calls(state: pathlib.Path, flash: pathlib.Path, label: str) -> int:
        raw = dump_state(state, flash, missing_address, missing_address + 4,
                         run / f"editor-{label}-missing.bin")
        return int.from_bytes(raw, "little")

    source_flash = run / "main-direct-third.flash"
    source_state = run / "main-direct-third.state"
    baseline_missing = missing_calls(source_state, source_flash, "before")
    image = (run / "attempt-0.bin").read_bytes()
    archive = int(startup["archive_address"], 16)
    report = {}
    final_flash = final_state = None
    for name, spec in CASES.items():
        flash = run / f"editor-probe-{name}.flash"
        shutil.copyfile(source_flash, flash)
        state = guest(run, f"editor-probe-{name}", flash,
                      source_state, spec["keys"], 800_000_000)
        lines = last_lines(run, state, flash, data, f"editor-probe-{name}")
        screenshot = run / f"archive-xip-editor-probe-{name}.png"
        screenshot_sha = hashlib.sha256(screenshot.read_bytes()).hexdigest()
        stage_log = run / f"archive-xip-editor-probe-{name}.log"
        missing = missing_calls(state, flash, name)
        if (lines != spec["console"] or screenshot_sha != spec["screen_sha256"]
                or missing != baseline_missing
                or flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image
                or not re.search(r"^resets: 0 ",
                                 stage_log.read_text(encoding="utf-8"), re.M)):
            raise RuntimeError(f"{name} editor template replay changed: {lines}")
        report[name] = {"keys": spec["keys"], "console": lines,
                        "screen_sha256": screenshot_sha,
                        "placeholder_calls_before": baseline_missing,
                        "placeholder_calls_after": missing,
                        "guest_reset_count": 0}
        final_flash, final_state = flash, state
        print(f"{name}: {lines}", flush=True)
    assert final_flash is not None and final_state is not None
    subprocess.run([sys.executable, str(pathlib.Path(__file__).with_name(
        "probe_main_quit.py")), str(run), "--start-flash", str(final_flash),
        "--start-state", str(final_state)], cwd=ROOT, check=True,
        stdout=subprocess.DEVNULL)
    quit_result = json.loads((run / "quit-summary.json").read_text())
    if not (quit_result["upstream_quit_to_original_smartpad"] and
            quit_result["os_allocator_lifecycle"]["firmware_release_traced"] and
            quit_result["aircr_resets"] == 0):
        raise RuntimeError("editor template replay did not quit and release OS memory")
    summary = {"firmware_version": "7.1.0.4421", "emulator_only": True,
               "physical_hardware_tested": False,
               "image_sha256": hashlib.sha256(image).hexdigest(),
               "cases": report, "normal_quit_and_os_release": True}
    (run / "editor-template-parity.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
