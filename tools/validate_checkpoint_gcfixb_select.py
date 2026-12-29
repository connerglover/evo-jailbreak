"""Select an Archive checkpoint on a guest GCFIXB flash copy."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import select
from audit_launcher_registry import ROOT, audit
from build_checkpoint_append_probe import FIXTURE_MANIFEST
from build_checkpoint_select_probe import build as build_selector
from validate_archive_wrap import KEYS, run


EXPECTED_SCREEN = "bd40dddfbf238758264c7d4789130275f5f9f5477db3129ac892dce126e51812"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_flash", type=Path)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="checkpoint-gcfixb-select-",
                                    dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(args.source_flash.resolve(), flash)
    before = flash.read_bytes()
    chosen = select(before, FIXTURE_MANIFEST)
    if chosen is None or (chosen.next_stage, chosen.sequence) != (7, 23):
        raise RuntimeError("source lacks the expected checkpoint")
    program = output / "CKSCAN.py"
    build_selector(program)
    sent = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(program), "CKSCAN", str(sent))
    screen = output / "select.png"
    report = run(output / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--screenshot", str(screen))
    digest = hashlib.sha256(screen.read_bytes()).hexdigest()
    if ("resets: 0 " not in report or digest != EXPECTED_SCREEN or
            flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
            before[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("selector failed or changed Archive/signed images")
    result = {"host_stage": chosen.next_stage,
              "host_sequence": chosen.sequence,
              "guest_result": "CHECKSCAN 42 7 23",
              "guest_resets": 0,
              "archive_and_signed_images_unchanged": True,
              "scope": "read-only guest selector on installed GCFIXB Archive",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
