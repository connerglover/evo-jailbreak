"""Validate the guarded FlowEVO diagnostic Quit path in the Evo emulator.

Run after EVO_MAIN_RAM_RESTORE_TRIAL=1 probe_phase3_guest.py --main-direct.
This does not establish RAM ownership or physical-hardware safety.
"""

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


def step(run: pathlib.Path, name: str, previous: str | None,
         keys: str, cycles: int, initial_flash: pathlib.Path | None = None,
         initial_state: pathlib.Path | None = None) -> tuple[pathlib.Path, pathlib.Path, pathlib.Path]:
    flash = run / f"{name}.flash"
    state = run / f"{name}.state"
    screenshot = run / f"{name}.png"
    source_flash = (run / f"{previous}.flash" if previous else
                    initial_flash or run / "attempt-1-pad-4-2.flash")
    source_state = (run / f"{previous}.state" if previous else
                    initial_state or run / "main-direct-third.state")
    if not source_flash.is_file() or not source_state.is_file():
        raise RuntimeError(f"missing matching flash/state for {name}")
    shutil.copyfile(source_flash, flash)
    command = [str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
               "--load-state", str(source_state), "--keys", keys,
               "--max-cycles", str(cycles), "--save-state", str(state),
               "--screenshot", str(screenshot)]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    log = result.stdout + result.stderr
    (run / f"{name}.log").write_text(log, encoding="utf-8")
    if result.returncode or "resets: 0 (" not in log or not screenshot.is_file():
        raise RuntimeError(f"{name} failed; inspect {run / f'{name}.log'}")
    return flash, state, screenshot


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_dir", type=pathlib.Path,
                        help="directory printed by the guarded main-direct probe")
    parser.add_argument("--start-flash", type=pathlib.Path,
                        help="flash snapshot for the first Quit step")
    parser.add_argument("--start-state", type=pathlib.Path,
                        help="state snapshot for the first Quit step")
    args = parser.parse_args()
    run = args.evidence_dir.resolve()
    if bool(args.start_flash) != bool(args.start_state):
        parser.error("--start-flash and --start-state must be supplied together")
    if not (run / "attempt-1.elf").is_file():
        raise RuntimeError("missing linked FlowEVO diagnostic ELF")
    pad_flash, pad_state, pad = step(run, "quit-smartpad", None,
                                     "+r1c5 +r1c4 wait=150 -r1c4 -r1c5",
                                     350_000_000, args.start_flash, args.start_state)
    marker = int.from_bytes(dump_state(pad_state, pad_flash, 0x2009c7bc, 0x2009c7c0,
                                       run / "quit-marker.bin"), "little")
    if marker != 0x52535452:
        raise RuntimeError(f"upstream Quit did not reach restore handoff: 0x{marker:08x}")
    _, _, home = step(run, "quit-home", "quit-smartpad", "r1c4", 200_000_000)
    flash, state, reopened = step(run, "quit-reopen", "quit-home",
                                  "down down down right right enter wait=300", 350_000_000)
    if sha256(pad) == sha256(home):
        raise RuntimeError("Quit key did not change the SmartPad screen")
    if sha256(pad) != sha256(reopened):
        raise RuntimeError("reopened SmartPad screen differs from post-Quit screen")
    slot = int.from_bytes(dump_state(state, flash, 0x200a75e0, 0x200a75e4,
                                     run / "quit-reopen-slot.bin"), "little")
    if slot != 0x00674390:
        raise RuntimeError(f"SmartPad callback slot was not restored: 0x{slot:08x}")
    report = {
        "diagnostic_only": True,
        "os_version": "7.1.0.4421",
        "upstream_quit_to_original_smartpad": True,
        "native_restore_marker": f"0x{marker:08x}",
        "smartpad_quit_to_home": True,
        "reopen_screen_matches": True,
        "smartpad_callback_slot": f"0x{slot:08x}",
        "aircr_resets": 0,
        "smartpad_screen_sha256": sha256(pad),
        "home_screen_sha256": sha256(home),
        "evidence_dir": str(run),
        "hardware_ready": False,
    }
    (run / "quit-summary.json").write_text(json.dumps(report, indent=2) + "\n",
                                            encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
