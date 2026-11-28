"""Replay a second XIPSCAN install, FlowEVO launch, and Quit in the emulator."""

from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    scanner = json.loads((run / "scanner-verify.json").read_text())
    if not scanner["guest_side_archive_scan"]:
        raise RuntimeError("run validate_xip_scanner.py first")
    source_flash = run / "quit-home.flash"
    source_state = run / "quit-home.state"
    if not source_flash.is_file() or not source_state.is_file():
        raise RuntimeError("run the console Quit replay first")
    flash = run / "reinstall-verify.flash"
    shutil.copyfile(source_flash, flash)

    def step(name: str, previous: pathlib.Path, keys: str, cycles: int,
             release_trace: bool = False) -> tuple[pathlib.Path, str]:
        state = run / f"reinstall-verify-{name}.state"
        command = [str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
                   "--load-state", str(previous), "--keys", keys,
                   "--max-cycles", str(cycles), "--save-state", str(state),
                   "--screenshot", str(run / f"reinstall-verify-{name}.png")]
        if release_trace:
            command += ["--trace-range", "0044ec6c..0044ed32"]
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        log = result.stdout + result.stderr
        (run / f"reinstall-verify-{name}.log").write_text(log, encoding="utf-8")
        if result.returncode or "resets: 0 (" not in log or "stop: cycle-limit" not in log:
            raise RuntimeError(f"second-session {name} failed: {log[-800:]}")
        return state, log

    def word(state: pathlib.Path, address: int) -> int:
        raw = dump_state(state, flash, address, address + 4,
                         run / "reinstall-verify-word.bin")
        return int.from_bytes(raw, "little")

    def descriptor(state: pathlib.Path) -> dict:
        raw = dump_state(state, flash, 0x2009b214, 0x2009b250,
                         run / "reinstall-verify-descriptor.bin")
        return {"category0_slot": int.from_bytes(raw[8:12], "little"),
                "handle_count": int.from_bytes(raw[56:60], "little")}

    before = descriptor(source_state)
    if before["category0_slot"] != 0 or word(source_state, 0x200a75e0) != 0x00674390:
        raise RuntimeError("SmartPad was not restored before second install")
    installed, _ = step("installed", source_state,
                        "right right right down down enter wait=300 enter wait=500",
                        500_000_000)
    pointer = word(installed, 0x2009c7ac)
    if word(installed, 0x200a75e0) != 0x2009c7a0 or pointer != int(
            scanner["installed_code_pointer"], 16):
        raise RuntimeError("second XIPSCAN run did not rehook SmartPad")
    home, _ = step("home", installed, "on wait=300 enter wait=300", 240_000_000)
    splash, _ = step("splash", home, "down down down right right enter wait=300",
                     450_000_000)
    main_state, _ = step("main", splash, "enter wait=300", 400_000_000)
    active = descriptor(main_state)
    if (active["category0_slot"] == 0 or
            active["handle_count"] != before["handle_count"] + 1):
        raise RuntimeError("second native session did not allocate OS work memory")
    quit_state, release = step("quit", main_state,
                               "+r1c5 +r1c4 wait=150 -r1c4 -r1c5",
                               350_000_000, True)
    after = descriptor(quit_state)
    if (after != before or word(quit_state, 0x200a75e0) != 0x00674390 or
            "N 0044ec6c:" not in release):
        raise RuntimeError("second native Quit did not release and restore SmartPad")
    report = {"diagnostic_only": True, "guest_side_reinstall": True,
              "second_installed_code_pointer": f"0x{pointer:08x}",
              "second_flowevo_launch": True,
              "allocator_before": before, "allocator_active": active,
              "allocator_after_quit": after,
              "firmware_release_traced": True,
              "smartpad_callback_restored": True,
              "aircr_resets": 0, "hardware_ready": False}
    (run / "reinstall-verify.json").write_text(json.dumps(report, indent=2) + "\n",
                                                 encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
