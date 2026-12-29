"""List RAM-clearing calls made after stock Reset RAM confirmation in emulator."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT
from trace_boot_validation import read_registers
from validate_archive_wrap import run


BREAKPOINT = "3808b8"  # Immediately before the OS calls its memory zeroer.


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("flash", type=Path)
    parser.add_argument("confirm_state", type=Path)
    parser.add_argument("--max-stops", type=int, default=16)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    output = Path(tempfile.mkdtemp(prefix="reset-ranges-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(args.flash.resolve(), flash)
    state = args.confirm_state.resolve()
    ranges = []
    terminal = ""
    for index in range(args.max_stops):
        next_state = output / f"stop-{index}.state"
        report = run(output / f"stop-{index}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(state),
                     "--keys", "2 wait=1000" if index == 0 else "wait=1000",
                     "--break", BREAKPOINT, "--max-cycles", "1200000000",
                     "--save-state", str(next_state))
        if f"stop: breakpoint pc=0x003808b8" not in report:
            terminal = report.splitlines()[0]
            break
        regs = read_registers(cli, bundle, flash, next_state, (4, 5, 6))
        base, length = regs[6], regs[5]
        ranges.append({"base": hex(base), "length": hex(length),
                       "end": hex(base + length), "third_arg": hex(regs[4]),
                       "covers_gcboot_ram_entry": base <= 0x2009ABB8 < base + length,
                       "covers_relocated_vector": base <= 0x20140000 < base + length})
        state = next_state
    summary = {"ranges": ranges, "terminal": terminal,
               "source_state": str(args.confirm_state.resolve()),
               "scope": "disposable stock emulator state",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
