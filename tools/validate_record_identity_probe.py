"""Run the identity probe on a disposable retired-record emulator fixture."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_record_identity_probe import build
from validate_archive_wrap import KEYS, run


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    fixture = ROOT / ".build/name-collision-probe/detail.flash"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="record-identity-probe-", dir=ROOT / ".build"))
    program = output / "IDENT.py"
    build(program, header_vma=0x00FFFFD4, record_length=498)
    flash = output / "working.flash"
    shutil.copyfile(fixture, flash)
    before = flash.read_bytes()
    state = output / "sent.state"
    run(output / "send.txt", str(target / "evo-jailbreak.exe"), str(bundle),
        str(flash), str(program), "IDENT", str(state))
    report = run(output / "run.txt", str(target / "evo-cli.exe"), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(state),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--screenshot", str(output / "screen.png"))
    after = flash.read_bytes()
    if ("resets: 0" not in report or
            before[16 + 0x680000:16 + 0x1000000] !=
            after[16 + 0x680000:16 + 0x1000000] or
            before[16 + 0x380000:16 + 0x680000] !=
            after[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("identity probe reset emulator or changed Archive/signed images")
    result = {"archive_and_signed_images_unchanged": True, "emulator_resets": 0,
              "evidence_dir": str(output),
              "scope": "synthetic retired 498-byte record; not hardware"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
