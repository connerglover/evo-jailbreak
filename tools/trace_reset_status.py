"""Follow the stock Reset RAM event status writes in a disposable emulator state.

Input is a state saved at the Reset RAM confirmation screen, after selecting
All RAM but before pressing 2:Yes. The supplied flash must match that state.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import shutil
import tempfile

from audit_launcher_registry import ROOT
from validate_archive_wrap import run


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("flash", type=Path)
    parser.add_argument("confirm_state", type=Path)
    parser.add_argument("--max-stops", type=int, default=32)
    args = parser.parse_args()
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    output = Path(tempfile.mkdtemp(prefix="reset-status-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(args.flash.resolve(), flash)
    state = args.confirm_state.resolve()
    events = []
    for index in range(args.max_stops):
        next_state = output / f"stop-{index}.state"
        report = run(output / f"stop-{index}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(state),
                     "--keys", "2 wait=1000" if index == 0 else "wait=1000",
                     "--watch-write", "200131fc", "--max-cycles", "1200000000",
                     "--save-state", str(next_state))
        match = re.search(r"stop: watchpoint pc=0x([0-9a-f]+) cycles=(\d+) "
                          r"addr=0x200131fc dir=Write value=0x([0-9a-f]+)", report)
        if not match:
            events.append({"stop": report.splitlines()[0]})
            break
        event = {"pc": "0x" + match[1], "cycles": int(match[2]),
                 "value": "0x" + match[3]}
        events.append(event)
        if int(match[3], 16) == 0x8000000C:
            break
        state = next_state
    summary = {"events": events, "source_state": str(args.confirm_state.resolve()),
               "scope": "disposable stock emulator state", "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
