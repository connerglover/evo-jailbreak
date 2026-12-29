"""Check Archive enumeration before and after guest GarbageCollect."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image

from audit_launcher_registry import ROOT
from build_evo_program import build


FLASHES = {
    "before_gc": ROOT / ".build/evop-emulate-v70vt3al/working.flash",
    "after_gc": ROOT / ".build/resident-gc-final-gc-05j3dxzy/working.flash",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before-flash", type=Path, default=FLASHES["before_gc"])
    parser.add_argument("--after-flash", type=Path, default=FLASHES["after_gc"])
    args = parser.parse_args()
    output = Path(tempfile.mkdtemp(prefix="evop-archive-directory-", dir=ROOT / ".build"))
    carrier = output / "ARCHDIR.py"
    build(ROOT / "sdk/examples/archive_directory.c", output / "ARCHDIR.evop",
          carrier, linked=True)
    checks = {}
    for label, flash in (("before_gc", args.before_flash),
                         ("after_gc", args.after_flash)):
        if not flash.is_file():
            raise RuntimeError(f"missing guest flash: {flash}")
        process = subprocess.run(
            [sys.executable, str(ROOT / "tools/emulate_evop.py"), str(carrier),
             "--name", "ARCHDIR", "--installed-flash", str(flash)],
            cwd=ROOT, capture_output=True, text=True)
        if process.returncode:
            raise RuntimeError(process.stdout + process.stderr)
        result = json.loads(process.stdout)
        pixel = Image.open(result["program_screenshot"]).convert("RGB").getpixel((150, 80))
        if pixel != (0, 255, 0):
            raise RuntimeError(f"{label}: Archive enumeration did not draw green: {pixel}")
        checks[label] = {"pixel": pixel, "evidence_dir": result["evidence_dir"]}
    result = {"checks": checks, "scope": "disposable guest emulator only"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
