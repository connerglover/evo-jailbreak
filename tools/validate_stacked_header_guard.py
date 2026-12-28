"""Confirm the delivered first EvoColor stage refuses a changed SmartPad header.

Only disposable synthetic emulator flash is edited. A trailing header name
padding byte is changed so the pinned hook stays bootable but its fingerprint
no longer matches the physical inventory.
"""

from __future__ import annotations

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
    source = ROOT / ".build/smartpad-reinstall-9lnbizzd/working.flash"
    stage = ROOT / "deliver/EVC1K0.py"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="stacked-header-guard-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(source, flash)
    contents = bytearray(flash.read_bytes())
    offset = 16 + 0x00FC3F98 + 43
    if contents[offset] != 0:
        raise RuntimeError("SmartPad header padding changed")
    contents[offset] = 1
    flash.write_bytes(contents)
    sent = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(stage), "EVC1K0", str(sent))
    before = flash.read_bytes()
    if before[16 + 0x680000:16 + 0x1000000] != contents[16 + 0x680000:16 + 0x1000000]:
        raise RuntimeError("transfer changed Archive")
    report = run(output / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--screenshot", str(output / "screen.png"))
    if ("resets: 0 " not in report or flash.read_bytes()[16 + 0x380000:] !=
            before[16 + 0x380000:]):
        raise RuntimeError("guard failure changed Archive or signed images")
    result = {"changed_header_padding_vma": "0x00fc3fc3",
              "delivered_first_stage_refused_write": True,
              "archive_and_signed_images_unchanged": True,
              "scope": "host-mutated synthetic emulator flash; not hardware",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
