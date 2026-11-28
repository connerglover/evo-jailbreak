"""Replay the two first keys reported to reset RAM on physical FlowEVO."""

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

from PIL import Image

from demo.flowce.validate_xip_archive_session import guest

EDITOR_PIXELS = "424175098e19ce316b19367127ee6469ed3e335e1be67c56e3c472d6e8bd8913"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("xip_scan_trial") and startup.get("owned_work_trial") and
            startup.get("direct_poll") and startup["heap_bytes"] == 200000):
        raise RuntimeError("requires the physical-trial image and direct-keypad mode")
    source_state = run / "startup-progress-0.state"
    source_flash = run / "before-smartpad.flash"
    result = {}
    for label, key in (("cos", "cos"), ("five", "5")):
        flash = run / f"first-key-{label}.flash"
        shutil.copyfile(source_flash, flash)
        state = guest(run, f"first-key-{label}", flash, source_state,
                      f"{key} wait=300", 300_000_000)
        screenshot = run / f"archive-xip-first-key-{label}.png"
        with Image.open(screenshot) as screen:
            pixels = hashlib.sha256(screen.convert("RGB").tobytes()).hexdigest()
        if pixels != EDITOR_PIXELS:
            raise RuntimeError(f"{label}: reviewed editor pixels changed: {pixels}")
        if not state.is_file():
            raise RuntimeError(f"{label}: guest state absent")
        result[label] = {"key": key, "editor_pixels_sha256": pixels,
                         "guest_reset_count": 0,
                         "screenshot_sha256": hashlib.sha256(
                             screenshot.read_bytes()).hexdigest()}
    report = {"firmware_version": "7.1.0.4421",
              "image_sha256": hashlib.sha256((run / "attempt-0.bin").read_bytes()).hexdigest(),
              "emulator_only": True,
              "physical_hardware_result": "first key reset RAM after splash",
              "cases": result}
    (run / "first-key-mismatch.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
