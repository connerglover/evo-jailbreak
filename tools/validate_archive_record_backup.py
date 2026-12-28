"""Test the RAM-list record export using a disposable synthetic Archive record."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import struct
import tempfile

from audit_launcher_registry import ROOT, audit
from build_archive_record_backup import build
from validate_archive_wrap import KEYS, run


HEADER = 0x00FC41B8


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="archive-record-backup-", dir=ROOT / ".build"))
    program = output / "BACKUP.py"
    build(program)
    if program.read_bytes() != (ROOT / "deliver/ArchiveRecordBackup10.py").read_bytes():
        raise RuntimeError("delivered backup program differs from rebuilt output")
    flash = output / "working.flash"
    shutil.copyfile(ROOT / ".build/name-collision-probe/detail.flash", flash)
    seeded = bytearray(flash.read_bytes())
    start = HEADER - 500
    if seeded[16 + start:16 + HEADER + 44] != bytes([255]) * 544:
        raise RuntimeError("synthetic record area is not erased")
    body = bytes((i * 73 + 11) & 255 for i in range(500))
    header = bytearray(44)
    struct.pack_into("<I", header, 0, 0x23455432)
    struct.pack_into("<I", header, 12, 10)
    struct.pack_into("<I", header, 16, 500)
    seeded[16 + start:16 + HEADER + 44] = body + header
    flash.write_bytes(seeded)
    before = flash.read_bytes()
    state = output / "sent.state"
    run(output / "send.txt", str(target / "evo-jailbreak.exe"), str(bundle),
        str(flash), str(program), "BACKUP", str(state))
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
        raise RuntimeError("backup program reset emulator or changed Archive/signed images")
    result = {"archive_and_signed_images_unchanged": True, "emulator_resets": 0,
              "evidence_dir": str(output),
              "scope": "host-seeded fake type-10 record; not hardware"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
