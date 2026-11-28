"""Check whether a retained FlowEVO Archive image executes on fresh guest boot.

This is a negative test for one transferred image and one boot interval, not
a general proof that the OS has no user-controlled autorun path.
"""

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

ROOT = pathlib.Path(__file__).resolve().parents[2]
BUNDLE = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
CLI = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
FLASH_HEADER = 16
STOCK_HOME_SHA256 = "a9e46fe62a7024878c4efe26ccd08f247e0ab0c06e2983e6d41504fce91b8e44"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path,
                        help="evidence_dir from probe_phase3_guest.py --main-fiber")
    args = parser.parse_args()
    source = args.run_dir.resolve()
    startup = json.loads((source / "startup-summary.json").read_text())
    if not (startup.get("callback_fiber_trial") and startup.get("xip_scan_trial")
            and startup.get("main1_traced")):
        raise RuntimeError("source is not a guest-delivered callback XIP image")
    archive = int(startup["archive_address"], 16)
    size = startup["image_bytes"]
    if not (0x00680000 <= archive < 0x01000000 and
            1_000_000 < size < 2_100_000 and archive + size <= 0x01000000):
        raise RuntimeError("unexpected Archive image bounds")
    original = source / "before-smartpad.flash"
    if not original.is_file():
        raise RuntimeError("matching installed guest flash is missing")
    boot_flash = source / "archive-boot.flash"
    screenshot = source / "archive-boot.png"
    shutil.copyfile(original, boot_flash)
    result = subprocess.run(
        [str(CLI), "run", str(BUNDLE), "--flash-file", str(boot_flash),
         "--max-cycles", "700000000", "--trace-range",
         f"{archive:08x}..{archive + size:08x}", "--screenshot", str(screenshot)],
        cwd=ROOT, capture_output=True, text=True)
    report = result.stdout + result.stderr
    (source / "archive-boot.txt").write_text(report, encoding="utf-8")
    trace = re.findall(r"^\s*\d+ N [0-9a-f]{8}:", report, re.M)
    if (result.returncode or "stop: cycle-limit" not in report or
            "resets: 0" not in report or trace):
        raise RuntimeError(f"Archive boot path changed: {report[-700:]}")
    start = FLASH_HEADER + archive
    before = original.read_bytes()[start:start + size]
    after = boot_flash.read_bytes()[start:start + size]
    if before != after:
        raise RuntimeError("Archive image bytes changed during the fresh boot")
    screen_hash = hashlib.sha256(screenshot.read_bytes()).hexdigest()
    if screen_hash != STOCK_HOME_SHA256:
        raise RuntimeError("fresh boot did not reach the stock Home grid")
    summary = {
        "firmware_version": "7.1.0.4421", "emulator_only": True,
        "fresh_boot_without_saved_ram": True,
        "archive_address": startup["archive_address"],
        "archive_image_bytes": size,
        "archive_image_sha256_before_and_after": hashlib.sha256(before).hexdigest(),
        "native_instructions_traced_in_archive_image": 0,
        "boot_cycles": 700_000_000, "guest_resets": 0,
        "stock_home_screenshot_sha256": screen_hash,
        "conclusion_scope": "this transferred image did not execute during this fresh boot interval",
        "other_archive_types_or_boot_hooks_excluded": False,
        "physical_hardware": "untested",
    }
    (source / "archive-boot-summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
