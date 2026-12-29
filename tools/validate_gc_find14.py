"""Run the read-only GCBOOT finder on a reconstructed post-GC emulator fixture."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_gc_find14 import build
from validate_archive_wrap import KEYS, run


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="gc-find14-", dir=ROOT / ".build"))
    program = output / "GCFIND.py"
    manifest = build(program)
    flash = output / "working.flash"
    shutil.copyfile(ROOT / ".build/post-gc-fixture-7qagsecs/working.flash", flash)
    before = flash.read_bytes()
    sent = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(program), "GCFIND", str(sent))
    screenshot = output / "screen.png"
    report = run(output / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--screenshot", str(screenshot))
    after = flash.read_bytes()
    if ("resets: 0 " not in report or
            after[16 + 0x380000:16 + 0x1000000] !=
            before[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("finder reset or changed signed images / Archive")
    summary = {"program_sha256": manifest["program_sha256"],
               "expected_lines": manifest["emulator_expected_lines"],
               "screenshot_sha256": hashlib.sha256(screenshot.read_bytes()).hexdigest(),
               "guest_resets": 0, "flash_unchanged": True,
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
