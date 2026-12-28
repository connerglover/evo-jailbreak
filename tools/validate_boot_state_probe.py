"""Check the read-only boot-state diagnostic against an installed emulator App."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_boot_state_probe import build
from validate_archive_wrap import KEYS, run


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installed_evidence_dir", type=Path)
    parser.add_argument("--bundle", type=Path,
                        default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path,
                        default=ROOT.parent / "ti84evo-emu/target/release")
    args = parser.parse_args()
    bundle, target = args.bundle.resolve(), args.target.resolve()
    audit(bundle)
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    output = Path(tempfile.mkdtemp(prefix="boot-state-probe-", dir=ROOT / ".build"))
    program = output / "BOOTSTATE.py"
    build(program)
    if program.read_bytes() != (ROOT / "deliver/BootState10.py").read_bytes():
        raise RuntimeError("checked-in boot-state diagnostic differs from rebuilt output")
    flash = output / "working.flash"
    shutil.copyfile(args.installed_evidence_dir / "working.flash", flash)
    before = flash.read_bytes()
    state = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(program), "BOOTSTAT", str(state))
    screenshot = output / "boot-state.png"
    report = run(output / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(state),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--screenshot", str(screenshot))
    after = flash.read_bytes()
    if ("resets: 0" not in report or
            after[16 + 0x680000:16 + 0x1000000] != before[16 + 0x680000:16 + 0x1000000] or
            after[16 + 0x380000:16 + 0x680000] != before[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("boot-state diagnostic changed flash or reset emulator")
    result = {"screen_sha256": hashlib.sha256(screenshot.read_bytes()).hexdigest(),
              "archive_and_signed_images_unchanged": True,
              "evidence_dir": str(output),
              "scope": "installed synthetic 10-record emulator layout only; no hardware"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
