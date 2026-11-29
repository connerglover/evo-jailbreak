"""Replay FlowCE's Config clock setter through the owned SmartPad callback.

The opt-in register write is OS 7.1.0.4421-specific. This validator checks
guest-facing emulator behavior and does not establish physical RTC safety.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from PIL import Image

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state
from demo.flowce.validate_xip_on_irq import ORIGINAL, SLOT, symbol

READBACK_PIXELS = "840c6340fa7ed8def7a350f5b7129e8d2452936415ab7ac65bb477108017f90f"


def crop_hash(path: pathlib.Path) -> str:
    with Image.open(path) as screen:
        return hashlib.sha256(screen.convert("RGB").crop(
            (20, 60, 300, 168)).tobytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    source = args.run_dir.resolve()
    startup = json.loads((source / "startup-summary.json").read_text())
    lifecycle = json.loads((source / "callback-fiber-summary.json").read_text())
    if not all(startup.get(key) for key in (
            "rtc_set_trial", "callback_fiber_trial", "owned_pic_data_trial",
            "owned_work_trial", "xip_reloc_trial", "xip_scan_trial",
            "main1_traced")) or startup.get("fiber_state") != 1:
        raise RuntimeError("source is not a clock-enabled owned callback image")
    image = source / "attempt-0.bin"
    image_hash = hashlib.sha256(image.read_bytes()).hexdigest()
    if (lifecycle.get("image_sha256") != image_hash or
            not lifecycle.get("guest_usb_delivery") or
            not lifecycle.get("quit_released_category0_allocation") or
            lifecycle.get("guest_resets_each_step") != 0):
        raise RuntimeError("callback lifecycle did not pass for this image")

    work = pathlib.Path(tempfile.mkdtemp(prefix="callback-rtc-", dir=ROOT / ".build/flowce"))
    flash = work / "trial.flash"
    shutil.copyfile(source / "before-smartpad.flash", flash)
    elf = source / "attempt-0.elf"
    data_delta = int(startup["actual_data_base"], 16) - int(startup["linked_data_base"], 16)
    actual_setter = symbol(elf, "set_time") + int(startup["flash_delta"])

    def address(name: str) -> int:
        return symbol(elf, name) + data_delta

    def word(state: pathlib.Path, addr: int, label: str) -> int:
        raw = dump_state(state, flash, addr, addr + 4, work / f"{label}.bin")
        return int.from_bytes(raw, "little")

    def step(label: str, state: pathlib.Path, keys: str, cycles: int,
             trace: bool = False) -> tuple[pathlib.Path, str]:
        target = work / f"{label}.state"
        command = [str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
                   "--load-state", str(state), "--keys", keys,
                   "--max-cycles", str(cycles), "--save-state", str(target),
                   "--screenshot", str(work / f"{label}.png")]
        if trace:
            command += ["--trace-range", f"0x{actual_setter:08x}..0x{actual_setter + 80:08x}"]
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        report = result.stdout + result.stderr
        (work / f"{label}.log").write_text(report)
        if result.returncode or "stop: cycle-limit" not in report or "resets: 0" not in report:
            raise RuntimeError(f"{label} failed: {report[-650:]}")
        return target, report

    splash = source / "startup-progress-0.state"
    more, _ = step("more", splash, "5 wait=300 graph wait=300", 700_000_000)
    file_menu, _ = step("file", more,
                        "down down down down down down enter wait=300", 500_000_000)
    config, _ = step("config", file_menu,
                     "down down down down down down down down down enter wait=300",
                     700_000_000)
    prompt, _ = step("prompt", config, "down enter wait=300", 450_000_000)
    set_state, trace = step("set", prompt, "1 2 decpnt 5 enter wait=300",
                            650_000_000, trace=True)
    if (f"N {actual_setter:08x}:" not in trace or
            "str r0, [r2, #68]" not in trace):
        raise RuntimeError("native RTC setter or register write was not traced")
    calls = word(set_state, address("evo_rtc_set_calls"), "set-calls")
    before = word(set_state, address("evo_rtc_set_before"), "set-before")
    after = word(set_state, address("evo_rtc_set_after"), "set-after")
    if (calls != 1 or (after >> 12) & 31 != 12 or
            (after >> 6) & 63 != 50 or (after & 63) != (before & 63)):
        raise RuntimeError(f"RTC write or second preservation failed: {calls}, {before:#x}, {after:#x}")

    readback, _ = step("readback", set_state, "enter wait=300", 320_000_000)
    readback_hash = crop_hash(work / "readback.png")
    if readback_hash != READBACK_PIXELS:
        raise RuntimeError("FlowCE did not display the checked 12.5 readback")
    invalid, _ = step("invalid", readback, "2 4 enter wait=300", 420_000_000)
    invalid_readback, _ = step("invalid-readback", invalid,
                               "enter wait=300", 320_000_000)
    if (word(invalid, address("evo_rtc_set_calls"), "invalid-calls") != 1 or
            crop_hash(work / "invalid-readback.png") != readback_hash):
        raise RuntimeError("out-of-range 24 hour input changed the RTC or readback")

    quit_state, _ = step("quit", set_state, "yequ wait=300", 300_000_000)
    on_slot = word(quit_state, SLOT, "quit-on-slot") if startup.get("on_trial") else None
    if (word(quit_state, 0x200A75E0, "quit-smartpad-slot") != 0x00674390 or
            word(quit_state, 0x2009B21C, "quit-allocation") != 0 or
            word(quit_state, 0x2009C798, "quit-path") != 0x71 or
            (on_slot is not None and on_slot != ORIGINAL)):
        raise RuntimeError("Quit failed to release RAM or restore SmartPad/ON")
    reopened, _ = step("reopen", quit_state,
                       "down down down right right enter wait=300", 450_000_000)
    if word(reopened, 0x200A75E0, "reopen-smartpad-slot") != 0x00674390:
        raise RuntimeError("usual SmartPad did not reopen")

    summary = {
        "firmware_version": "7.1.0.4421",
        "image_sha256": image_hash,
        "guest_delivery": "USB Archive module, SmartPad callback",
        "source_menu_path": "More > File > Config > Set time",
        "native_set_time_entry": f"0x{actual_setter:08x}",
        "native_set_time_traced": True,
        "rtc_before": f"0x{before:08x}",
        "rtc_after": f"0x{after:08x}",
        "hours": 12,
        "minutes": 50,
        "seconds_preserved": True,
        "readback_pixels_sha256": readback_hash,
        "invalid_24_hours_rejected": True,
        "original_on_callback_after_quit": f"0x{on_slot:08x}" if on_slot is not None else None,
        "usual_smartpad_reopened": True,
        "guest_resets_each_step": 0,
        "physical_hardware": "untested",
    }
    output = json.dumps(summary, indent=2) + "\n"
    (work / "summary.json").write_text(output)
    print(output, end="")
    print(f"evidence_dir: {work}")


if __name__ == "__main__":
    main()
