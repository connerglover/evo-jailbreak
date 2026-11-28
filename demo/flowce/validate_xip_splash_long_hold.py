"""Hold the first splash key for one second in the owned XIP guest image."""

from __future__ import annotations

import pathlib
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)  # The adjacent inspect.py must not shadow Python's stdlib.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import argparse
import hashlib
import json
import shutil
import struct
import tempfile

from PIL import Image

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state
from demo.flowce.validate_xip_archive_session import checked
from demo.flowce.validate_xip_on_irq import symbol


IMAGE_SHA256 = "a865bcc56d9e6b6d955708f2da7a6a09c284c83bbde9cda8d08c477740aa2871"
EDITOR_RGB_SHA256 = "ab49d602e5a342da3506f2f0647e04dfed065e113629e01edc27ded224579e0c"
SLOT = 0x200A75E0
DESCRIPTOR = 0x2009B21C


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("xip_scan_trial") and startup.get("owned_work_trial") and
            startup.get("direct_poll") and startup["heap_bytes"] == 200000):
        raise RuntimeError("requires the 200 KB owned XIP direct-input guest image")
    image = (run / "attempt-0.bin").read_bytes()
    digest = hashlib.sha256(image).hexdigest()
    if digest != IMAGE_SHA256:
        raise RuntimeError(f"image changed; review this baseline first: {digest}")
    out = pathlib.Path(tempfile.mkdtemp(prefix="splash-hold-", dir=ROOT / ".build/flowce"))
    source = run / "startup-progress-0.state"
    source_flash = run / "main-direct-before-first.flash"
    flash = out / "calc.flash"
    shutil.copyfile(source_flash, flash)

    def word(state: pathlib.Path, address: int, label: str) -> int:
        raw = dump_state(state, flash, address, address + 4, out / f"{label}.bin")
        return struct.unpack("<I", raw)[0]

    data_base = int(startup["actual_data_base"], 16)
    linked_base = int(startup["linked_data_base"], 16)
    key_returns = data_base + symbol(run / "attempt-0.elf", "evo_input_returns") - linked_base
    before = {"descriptor": word(source, DESCRIPTOR, "before-descriptor"),
              "slot": word(source, SLOT, "before-slot"),
              "input_returns": word(source, key_returns, "before-returns")}
    if before["slot"] != 0x2009C7A0 or not 0x20000000 <= before["descriptor"] < 0x20180000:
        raise RuntimeError(f"splash is not running through the expected owned callback: {before}")

    result = checked([str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
                      "--load-state", str(source),
                      "--keys", "+5 wait=1000 -5 wait=300",
                      "--max-cycles", "1000000000",
                      "--watch-write", f"{DESCRIPTOR:08x}",
                      "--watch-write", f"{SLOT:08x}",
                      "--save-state", str(out / "after.state"),
                      "--screenshot", str(out / "after.png")], out / "replay.log")
    if "stop: cycle-limit" not in result or "resets: 0" not in result:
        raise RuntimeError(f"hold triggered a write or reset: {result[-400:]}")
    with Image.open(out / "after.png") as screenshot:
        rgb_sha = hashlib.sha256(screenshot.convert("RGB").tobytes()).hexdigest()
    if rgb_sha != EDITOR_RGB_SHA256:
        raise RuntimeError(f"editor screen changed after the long hold: {rgb_sha}")
    after_state = out / "after.state"
    after = {"descriptor": word(after_state, DESCRIPTOR, "after-descriptor"),
             "slot": word(after_state, SLOT, "after-slot"),
             "input_returns": word(after_state, key_returns, "after-returns")}
    if (after["descriptor"] != before["descriptor"] or
            after["slot"] != before["slot"] or
            after["input_returns"] <= before["input_returns"]):
        raise RuntimeError(f"key lifecycle changed: {before} -> {after}")
    archived = int(startup["archive_address"], 16)
    if flash.read_bytes()[archived + 16:archived + 16 + len(image)] != image:
        raise RuntimeError("Archive executable image changed during the key hold")

    report = {
        "firmware_version": "7.1.0.4421", "physical_hardware_tested": False,
        "image_sha256": digest, "key": "5", "hold_ms": 1000,
        "post_release_wait_ms": 300, "guest_reset_count": 0,
        "descriptor_and_launcher_slot_writes": 0,
        "descriptor_before_after": f"0x{before['descriptor']:08x}",
        "launcher_slot_before_after": f"0x{before['slot']:08x}",
        "input_returns_before": before["input_returns"],
        "input_returns_after": after["input_returns"],
        "editor_rgb_sha256": rgb_sha,
        "scope": "current image is emulator-only; earlier physical full-image variants reset at first key",
    }
    (out / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    print(f"evidence_dir: {out}")


if __name__ == "__main__":
    main()
