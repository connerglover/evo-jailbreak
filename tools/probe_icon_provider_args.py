"""Inspect the Home icon provider call in a disposable emulator fixture."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from probe_current_icon_gc import SOURCE, records
from trace_boot_validation import read_registers
from validate_archive_wrap import run


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    source_state = SOURCE.parent / "reset-home.state"
    icon = records(SOURCE.read_bytes())["BOOTICON"]
    provider = icon["data"] + 320
    output = Path(tempfile.mkdtemp(prefix="icon-provider-args-", dir=ROOT / ".build"))
    result = {}
    for label, keys, redraw in (("selected", "down down down down wait=500", "right"),
                                ("away", "down down down down right wait=500", "left")):
        flash = output / f"{label}.flash"
        shutil.copyfile(SOURCE, flash)
        ready = output / f"{label}-ready.state"
        ready_report = run(output / f"{label}-ready.txt", str(cli), "run", str(bundle),
                           "--flash-file", str(flash), "--load-state", str(source_state),
                           "--keys", keys, "--max-cycles", "400000000",
                           "--save-state", str(ready),
                           "--screenshot", str(output / f"{label}-ready.png"))
        if "stop: cycle-limit" not in ready_report:
            raise RuntimeError(f"{label}: failed to prepare Home state")
        state = output / f"{label}.state"
        report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(ready),
                     "--keys", redraw + " wait=100", "--max-cycles", "400000000",
                     "--break", f"{provider:08x}", "--save-state", str(state))
        if f"stop: breakpoint pc=0x{provider:08x}" not in report:
            raise RuntimeError(f"{label}: provider breakpoint not reached: {report}")
        regs = read_registers(cli, bundle, flash, state, tuple(range(16)))
        result[label] = {"registers": {f"r{key}": f"0x{value:08x}" for key, value in regs.items()},
                         "report": report.strip()}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"evidence_dir": str(output), **result}, indent=2))


if __name__ == "__main__":
    main()
