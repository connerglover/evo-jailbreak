"""Trace the OS resource load that overwrites the SmartPad callback after FlowCE's first key."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import struct
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

ROOT = pathlib.Path(__file__).resolve().parents[2]
ENTRY = ROOT / "target/release/trace_guest_break.exe"
WATCH = ROOT / "target/release/watch_guest_write.exe"


def run(name: str, command: list[str], output: pathlib.Path) -> str:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    text = result.stdout + result.stderr
    (output / f"{name}.log").write_text(text, encoding="utf-8")
    if result.returncode:
        raise RuntimeError(f"{name} failed: {text[-1500:]}")
    return text


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path,
                        help="output of probe_phase3_guest.py --main-key")
    parser.add_argument("--output", type=pathlib.Path,
                        default=ROOT / ".build/flowce/callback-reload-validation")
    args = parser.parse_args()
    source = args.run_dir.resolve()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    summary = json.loads((source / "key-summary.json").read_text())
    if (not summary["upstream_console_getline_reached"] or
            not summary["upstream_getkey_reached_again"] or
            summary["input_returns"] < 1 or summary["key_events"] < 1 or
            summary["post_key_smartpad_slot"] != "0x00674390" or
            summary["lifecycle_survived"]):
        raise RuntimeError("source state is not after FlowCE's first key")
    state = source / "main-key-getkey.state"
    flash = source / "main-key-pre-reload.flash"
    if not state.is_file() or not flash.is_file():
        raise RuntimeError("first-key state and matching flash are required")
    resource_start = struct.unpack_from("<I", flash.read_bytes(), 16 + 0x00380200)[0]
    if resource_start != 0x20093000:
        raise RuntimeError("firmware resource destination differs")
    run("build", ["cargo", "build", "--release", "--bin", "trace_guest_break",
                  "--bin", "watch_guest_write"], out)

    entry_flash = out / "entry.flash"
    write_flash = out / "write.flash"
    shutil.copyfile(flash, entry_flash)
    shutil.copyfile(flash, write_flash)
    entry = run("loader-entry", [str(ENTRY), str(entry_flash), str(state),
                                 "0x00380208", "none", str(out / "entry.state")], out)
    write = run("callback-overwrite", [str(WATCH), str(write_flash), str(state),
                                       "0x200a75e0", str(out / "write.state"),
                                       "none"], out)
    if ("Breakpoint(3670536)" not in entry or
            "pc=0x00380208" not in entry or
            "lr=0x00102605" not in entry or
            "0044bc9c: bx r0" not in entry or
            "guest resets=0" not in entry):
        raise RuntimeError("firmware resource-loader entry trace changed")
    if ("Watchpoint { addr: 537556448, dir: Write, value: 144, pc: 4706578 }" not in write or
            "r0=0x00613323 r1=0x200a75e1 r2=0x200a7e30" not in write or
            "0047d112: strb.w r6, [r1], #1" not in write or
            "guest resets=0" not in write):
        raise RuntimeError("SmartPad callback overwrite trace changed")
    report = {
        "firmware_version": "7.1.0.4421",
        "emulator_only": True,
        "physical_hardware_tested": False,
        "source_image_sha256": hashlib.sha256((source / "attempt-1.bin").read_bytes()).hexdigest(),
        "first_key_already_delivered": "1",
        "follow_up_key_injected": False,
        "resource_loader_stub": "0x00380208",
        "resource_loader_caller_lr": "0x00102605",
        "resource_destination_start": f"0x{resource_start:08x}",
        "callback_slot": "0x200a75e0",
        "callback_overwrite_pc": "0x0047d112",
        "callback_new_first_byte": "0x90",
        "compressed_source_cursor_after_read": "0x00613323",
        "destination_cursor_after_write": "0x200a75e1",
        "destination_end": "0x200a7e30",
        "guest_reset_count": 0,
        "post_reload_callback_slot": summary["post_key_smartpad_slot"],
        "cause_of_loader_request_identified": False,
    }
    (out / "verify.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
