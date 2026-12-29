"""Run the read-only launcher probe on the compact two-App emulator fixture."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_dual_app_state import build
from validate_archive_wrap import KEYS, run


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-flash", type=Path)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    source = (args.source_flash.resolve() if args.source_flash else
              ROOT / ".build/stacked-original-app-g8bzh95o/color.flash")
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="dual-app-state-", dir=ROOT / ".build"))
    program = output / "APPSTATE.py"
    build(program)
    if program.read_bytes() != (ROOT / "deliver/APPSTATE.py").read_bytes():
        raise RuntimeError("delivered launcher probe differs from rebuild")
    flash = output / "working.flash"
    shutil.copyfile(source, flash)
    before = flash.read_bytes()
    sent = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(program), "APPSTATE", str(sent))
    if flash.read_bytes()[16 + 0x380000:16 + 0x1000000] != before[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError("probe transfer changed Archive or signed images")
    screen = output / "screen.png"
    report = run(output / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--screenshot", str(screen))
    if ("resets: 0 " not in report or
            flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
            before[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("read-only launcher probe reset or changed flash")
    result = {"program_sha256": hashlib.sha256(program.read_bytes()).hexdigest(),
              "screenshot_sha256": hashlib.sha256(screen.read_bytes()).hexdigest(),
              "archive_and_signed_images_unchanged": True,
              "scope": "synthetic compact EvoColor plus SmartPad emulator fixture; no physical result",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
