"""Drive FlowCE's Config clock setter through a guest-facing native UI path."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import struct
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from PIL import Image

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state
from demo.flowce.validate_xip_archive_session import checked, guest
from demo.flowce.validate_xip_on_irq import symbol

READBACK_PIXELS = "bde62a877361d1410b3feee688d8f8b287f4badb68fbcae1e9c7274d1d21cbf9"
FRACTIONAL_READBACK_PIXELS = "cd330533babeba5834b2deff2e34f87e4509b6d5d870718ef6c6cc5f7309dd67"


def crop_hash(path: pathlib.Path) -> str:
    with Image.open(path) as source:
        return hashlib.sha256(source.convert("RGB").crop(
            (20, 60, 300, 168)).tobytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not all(startup.get(key) for key in ("rtc_set_trial", "direct_poll",
                                                "xip_scan_trial", "owned_work_trial")):
        raise RuntimeError("requires the RTC-enabled OS-owned XIP guest run")
    image = (run / "attempt-0.bin").read_bytes()
    archive = int(startup["archive_address"], 16)
    flash = run / "rtc-set-verify.flash"
    shutil.copyfile(run / "main-direct-third.flash", flash)
    if flash.read_bytes()[16 + archive:16 + archive + len(image)] != image:
        raise RuntimeError("RTC trial image absent from Archive")
    base = run / "main-direct-third.state"
    more = guest(run, "rtc-more", flash, base, "graph wait=300", 300_000_000)
    file_menu = guest(run, "rtc-file", flash, more,
                      "down " * 6 + "enter wait=300", 500_000_000)
    config = guest(run, "rtc-config", flash, file_menu,
                   "down " * 9 + "enter wait=300", 700_000_000)
    prompt = guest(run, "rtc-prompt", flash, config,
                   "down enter wait=300", 450_000_000)
    linked_setter = symbol(run / "attempt-0.elf", "set_time")
    actual_setter = linked_setter + int(startup["flash_delta"])
    set_state = run / "rtc-set.state"
    trace = checked([str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
                     "--load-state", str(prompt), "--keys",
                     "1 2 decpnt 5 enter wait=300", "--max-cycles", "650000000",
                     "--trace-range", f"{actual_setter:08x}..{actual_setter + 80:08x}",
                     "--screenshot", str(run / "rtc-set.png"),
                     "--save-state", str(set_state)], run / "rtc-set-trace.log")
    if f"N {actual_setter:08x}:" not in trace or "resets: 0 (" not in trace:
        raise RuntimeError("native RTC setter did not execute cleanly")
    readback = guest(run, "rtc-readback", flash, set_state,
                     "enter wait=300", 320_000_000)
    readback_pixels = crop_hash(run / "archive-xip-rtc-readback.png")
    if readback_pixels != READBACK_PIXELS:
        raise RuntimeError("FlowCE did not read back 12.5 from the RTC")

    data_delta = int(startup["actual_data_base"], 16) - int(
        startup["linked_data_base"], 16)
    addresses = {name: symbol(run / "attempt-0.elf", name) + data_delta
                 for name in ("evo_rtc_set_calls", "evo_rtc_set_before",
                              "evo_rtc_set_after")}

    def counter(state: pathlib.Path, name: str, label: str,
                active_flash: pathlib.Path = flash) -> int:
        address = addresses[name]
        raw = dump_state(state, active_flash, address, address + 4,
                         run / f"rtc-{label}-{name}.bin")
        return struct.unpack("<I", raw)[0]

    count = counter(set_state, "evo_rtc_set_calls", "after-set")
    before = counter(set_state, "evo_rtc_set_before", "after-set")
    after = counter(set_state, "evo_rtc_set_after", "after-set")
    if (count != 1 or (after >> 12) & 31 != 12 or
            (after >> 6) & 63 != 50 or (after & 63) != (before & 63)):
        raise RuntimeError(f"RTC write or second preservation failed: {count}, {before:#x}, {after:#x}")

    invalid = guest(run, "rtc-invalid", flash, readback,
                    "2 4 enter wait=300", 420_000_000)
    invalid_count = counter(invalid, "evo_rtc_set_calls", "after-invalid")
    if invalid_count != 1:
        raise RuntimeError("out-of-range 24 hour input called the RTC setter")
    invalid_readback = guest(run, "rtc-invalid-readback", flash, invalid,
                             "enter wait=300", 320_000_000)
    if crop_hash(run / "archive-xip-rtc-invalid-readback.png") != READBACK_PIXELS:
        raise RuntimeError("invalid time changed the displayed clock")
    after_menu = guest(run, "rtc-after-menu", flash, set_state,
                       "clear wait=300 clear wait=300", 600_000_000)
    checked([sys.executable, str(ROOT / "demo/flowce/probe_main_quit.py"),
             str(run), "--start-flash", str(flash), "--start-state",
             str(after_menu)], run / "rtc-quit.log")
    quit_result = json.loads((run / "quit-summary.json").read_text())
    if (not quit_result.get("reopen_screen_matches") or
            quit_result.get("smartpad_callback_slot") != "0x00674390" or
            quit_result.get("aircr_resets") != 0):
        raise RuntimeError("normal Quit after setting time did not restore SmartPad")

    fractional_flash = run / "rtc-fractional.flash"
    shutil.copyfile(flash, fractional_flash)
    fractional = guest(run, "rtc-fractional", fractional_flash, prompt,
                       "1 2 decpnt 3 4 enter wait=300", 650_000_000)
    fractional_readback = guest(run, "rtc-fractional-readback", fractional_flash,
                                fractional, "enter wait=300", 320_000_000)
    fractional_after = counter(fractional, "evo_rtc_set_after", "fractional",
                               fractional_flash)
    if ((fractional_after >> 6) & 63 != 33 or
            crop_hash(run / "archive-xip-rtc-fractional-readback.png") !=
            FRACTIONAL_READBACK_PIXELS or
            counter(fractional_readback, "evo_rtc_set_calls", "fractional-readback",
                    fractional_flash) != 1):
        raise RuntimeError("pinned FlowCE HH.mm truncation case changed")
    stages = ("more", "file", "config", "prompt", "readback", "invalid",
              "after-menu",
              "invalid-readback", "fractional", "fractional-readback")
    if any("resets: 0 (" not in (run / f"archive-xip-rtc-{stage}.log").read_text()
           for stage in stages):
        raise RuntimeError("guest reset during RTC menu validation")
    report = {
        "os_version": "7.1.0.4421",
        "diagnostic_only": True,
        "physical_hardware_tested": False,
        "image_sha256": hashlib.sha256(image).hexdigest(),
        "native_set_time_entry": f"0x{actual_setter:08x}",
        "native_set_time_traced": True,
        "source_menu_path": "More > File > Config > Set time",
        "input": "12.5",
        "rtc_before": f"0x{before:08x}",
        "rtc_after": f"0x{after:08x}",
        "hours": 12,
        "minutes": 50,
        "seconds_preserved": True,
        "readback_pixels_sha256": readback_pixels,
        "invalid_24_hours_rejected": True,
        "upstream_12_34_input_readback": "12.33",
        "normal_quit_restored_smartpad": True,
        "guest_reset_count": 0,
    }
    (run / "rtc-set-summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
