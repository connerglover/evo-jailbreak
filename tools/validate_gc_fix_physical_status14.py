"""Emulate the read-only physical GCFIXA stage-status probe at four states."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from validate_archive_wrap import KEYS, run


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="gc-fix-physical-status-",
                                    dir=ROOT / ".build"))
    program = ROOT / "deliver/GcFixPhysicalStageStatus14.py"
    cases = {
        "initial": ROOT / ".build/post-gc-order-hypothesis/working.flash",
        "retired": ROOT / ".build/gc-fix14-q4ma8xm4/intermediate.flash",
        "tail": ROOT / ".build/gc-fix14-q4ma8xm4/intermediate-tail.flash",
        "installed": ROOT / ".build/gc-fix14-q4ma8xm4/working.flash",
    }
    results = {}
    for label, source in cases.items():
        flash = output / f"{label}.flash"
        shutil.copyfile(source, flash)
        original = flash.read_bytes()
        sent = output / f"{label}.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle),
            str(flash), str(program), "PFSTATUS", str(sent))
        screen = output / f"{label}.png"
        report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(sent),
                     "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screen))
        if ("resets: 0 " not in report or
                flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
                original[16 + 0x380000:16 + 0x1000000]):
            raise RuntimeError(f"{label}: probe reset or changed flash")
        results[label] = {"guest_resets": 0, "flash_unchanged": True,
                          "screen_sha256": hashlib.sha256(screen.read_bytes()).hexdigest()}
    summary = {"cases": results, "evidence_dir": str(output),
               "scope": "four disposable emulator stage states"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
