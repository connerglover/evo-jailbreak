"""Replay the two first keys reported to reset RAM on physical FlowEVO."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import shutil
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from PIL import Image

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT
from demo.flowce.validate_flowevo_hardware_launcher import read_word
from demo.flowce.validate_xip_archive_session import checked, guest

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
    image = (run / "attempt-0.bin").read_bytes()
    image_hash = hashlib.sha256(image).hexdigest()
    manifest = json.loads((ROOT / "deliver/FLOWRUN/manifest.json").read_text())
    if image_hash != manifest["image_sha256"]:
        raise RuntimeError("run image differs from the physically tried FLOWRUN image")
    source_state = run / "startup-progress-0.state"
    source_flash = run / "before-smartpad.flash"
    if source_flash.read_bytes()[16:].find(image) < 0:
        raise RuntimeError("matching full image is absent from source Archive")
    descriptor_slot = 0x2009B21C
    header_before = read_word(source_state, source_flash, descriptor_slot,
                              run / "first-key-header-before.bin")
    if not 0x20000000 <= header_before < 0x201FFFF8:
        raise RuntimeError("full image has no OS allocation at the splash")
    data_before = header_before + 8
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
        if label == "five":
            header_after = read_word(state, flash, descriptor_slot,
                                     run / "first-key-header-after.bin")
            data_after = header_after + 8
            if (header_after, data_after) != (header_before, data_before):
                raise RuntimeError("OS allocation moved across the 5 key in the emulator")
    irq_entries = {}
    for label, address, end in (("matrix_irq13", 0x0010E05C, 0x0010E1DA),
                                ("on_irq0", 0x00114188, 0x001141E0)):
        flash = run / f"first-key-{label}.flash"
        shutil.copyfile(source_flash, flash)
        trace = checked([str(CLI), "run", str(BUNDLE), "--flash-file",
                         str(flash), "--load-state", str(source_state),
                         "--keys", "5 wait=300", "--max-cycles", "300000000",
                         "--trace-range", f"{address:08x}..{end:08x}"],
                        run / f"first-key-{label}-trace.log")
        if "resets: 0 (" not in trace:
            raise RuntimeError(f"{label}: guest reset during first-key trace")
        irq_entries[label] = len(re.findall(rf"N {address:08x}:", trace))
    if irq_entries["matrix_irq13"] < 1 or irq_entries["on_irq0"] != 0:
        raise RuntimeError(f"first key used unexpected firmware IRQs: {irq_entries}")
    report = {"firmware_version": "7.1.0.4421",
              "image_sha256": image_hash,
              "emulator_only": True,
              "physical_hardware_result": "first key reset RAM after splash",
              "five_key_firmware_irq_entries": irq_entries,
              "five_key_os_allocation": {
                  "descriptor_header_before": f"0x{header_before:08x}",
                  "descriptor_header_after": f"0x{header_after:08x}",
                  "data_before": f"0x{data_before:08x}",
                  "data_after": f"0x{data_after:08x}"},
              "cases": result}
    (run / "first-key-mismatch.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
