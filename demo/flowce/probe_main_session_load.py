"""Reload the diagnostic RAM session through FlowEVO's guest-facing File menu.

Run after EVO_MAIN_RAM_FILE_TRIAL=1 probe_phase3_guest.py --main-direct.
This does not test Archive, fresh boot, or physical hardware.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import shutil
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state
from demo.flowce.probe_main_session import symbols


def step(run: pathlib.Path, name: str, prior: str, keys: str,
         source_flash: pathlib.Path, trace: str | None = None) -> tuple[pathlib.Path, pathlib.Path, str]:
    flash = run / f"session-{name}.flash"
    state = run / f"session-{name}.state"
    screenshot = run / f"session-{name}.png"
    shutil.copyfile(source_flash, flash)
    command = [str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
               "--load-state", str(run / prior), "--keys", keys,
               "--max-cycles", "300000000", "--save-state", str(state),
               "--screenshot", str(screenshot)]
    if trace:
        command += ["--trace-range", trace]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    log = result.stdout + result.stderr
    (run / f"session-{name}.log").write_text(log, encoding="utf-8")
    if result.returncode or "resets: 0 (" not in log or not screenshot.is_file():
        raise RuntimeError(f"session {name} failed: {log[-500:]}")
    return flash, state, log


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.evidence_dir.resolve()
    elf = run / "attempt-1.elf"
    names = symbols(elf)
    listing = subprocess.run(["arm-none-eabi-nm", str(elf)], cwd=ROOT,
                             check=True, capture_output=True, text=True).stdout
    def address(name: str) -> int:
        match = re.search(rf"^([0-9a-f]+) [A-Za-z] {re.escape(name)}$", listing, re.M)
        if not match:
            raise RuntimeError(f"missing {name}")
        return int(match[1], 16)

    def word(state: pathlib.Path, flash: pathlib.Path, where: int, label: str) -> int:
        raw = dump_state(state, flash, where, where + 4, run / f"session-{label}.bin")
        return int.from_bytes(raw, "little")

    originals = list(run.glob("attempt-1-pad-*.flash"))
    if len(originals) != 1:
        raise RuntimeError(f"expected one selected flash, found {len(originals)}")
    original = originals[0]
    before = run / "main-direct-third.state"
    reads_before = word(before, original, address("evo_diagnostic_file_reads"), "reads-before")
    length_before = word(before, original, names["evo_session_length"], "length-before")
    if length_before < 8:
        raise RuntimeError("the native session record was not saved")

    flash, state, _ = step(run, "menu", "main-direct-third.state",
                           "graph wait=300", original)
    flash, state, _ = step(run, "file", "session-menu.state",
                           "down down down down down down enter wait=300", flash)
    flash, state, _ = step(run, "browser", "session-file.state",
                           "down down enter wait=300", flash)
    loader = address("_Z23load_console_state_smemPKc")
    flash, state, log = step(run, "loaded", "session-browser.state",
                             "enter wait=300", flash,
                             f"{loader:08x}..{loader + 4:08x}")
    if f"N {loader:08x}:" not in log:
        raise RuntimeError("upstream native session loader was not traced")
    reads_after = word(state, flash, address("evo_diagnostic_file_reads"), "reads-after")
    count = word(state, flash, address("Last_Line"), "last-line")
    base = word(state, flash, address("Line"), "line-base")
    slot = word(state, flash, 0x200a75e0, "smartpad-slot")
    if not (0x200c4c00 <= base < 0x200f0000 and 0 <= count < 32):
        raise RuntimeError(f"loaded history is outside diagnostic heap: {base:#x}, {count}")
    lines = []
    for index in range(count):
        pointer = word(state, flash, base + 16 * index, f"line-{index}-pointer")
        if not 0x200c4c00 <= pointer < 0x200f0000:
            raise RuntimeError(f"loaded line {index} has invalid pointer {pointer:#x}")
        raw = dump_state(state, flash, pointer, pointer + 32,
                         run / f"session-line-{index}.bin")
        lines.append(raw.split(b"\0", 1)[0].decode("latin1"))
    expected = ["1+1", "2", "2+3", "5", "(2+3)*2"]
    if lines != expected or reads_after <= reads_before or slot != 0x2009c7a0:
        raise RuntimeError(f"session menu reload failed: {lines}, reads {reads_before}->{reads_after}, slot {slot:#x}")
    report = {"diagnostic_only": True, "os_version": "7.1.0.4421",
              "upstream_load_traced": True, "guest_file_menu_opened": True,
              "guest_session_browser_opened": True, "session_bytes": length_before,
              "file_reads_before": reads_before, "file_reads_after": reads_after,
              "restored_history": lines, "smartpad_slot": f"0x{slot:08x}",
              "aircr_resets": 0, "archive_persistence": False,
              "hardware_ready": False, "evidence_dir": str(run)}
    (run / "session-load-summary.json").write_text(json.dumps(report, indent=2) + "\n",
                                                        encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
