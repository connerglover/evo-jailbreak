"""Show whether an archived Python script appears in File Manager on cold boot."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from validate_archive_wrap import run


FILE_MANAGER_EMPTY_SHA256 = (
    "67dd1388ef58a251b242e5325f0dbf6b7b478b2d8417dcff3b87899d1379c1b6")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_flash", type=Path)
    parser.add_argument("program_name", help="name of an archived type-15 script")
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="archive-python-filemanager-",
                                   dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(args.source_flash.resolve(), flash)
    before = flash.read_bytes()
    matching = [item for item in entries(before)
                if item.name == args.program_name and item.status == 255]
    if len(matching) != 1:
        raise RuntimeError("expected exactly one active archived script")
    screen = output / "file-manager.png"
    report = run(output / "file-manager.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash),
                 "--keys", "wait=2500 right right right down down enter wait=300",
                 "--max-cycles", "800000000", "--screenshot", str(screen))
    if ("resets: 0 " not in report or
            hashlib.sha256(screen.read_bytes()).hexdigest() !=
            FILE_MANAGER_EMPTY_SHA256 or
            before[16 + 0x380000:16 + 0x1000000] !=
            flash.read_bytes()[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("archived-script File Manager control changed")
    summary = {"archived_program": args.program_name,
               "archive_record_bytes": matching[0].length + 44,
               "cold_file_manager_empty": True,
               "archive_and_signed_images_unchanged": True,
               "scope": "disposable emulator with no saved RAM state",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
