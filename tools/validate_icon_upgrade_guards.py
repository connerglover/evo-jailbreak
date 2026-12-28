"""Check ICON0 refusal paths on disposable fourteen-record emulator flash."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from validate_archive_wrap import KEYS, run


SOURCE = ROOT / ".build/stacked-original-app-g8bzh95o/working.flash"
PROGRAM = ROOT / "deliver/ICON0.py"
MANIFEST = ROOT / "deliver/IconUpgrade14.json"


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    audit(bundle)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if (manifest["diagnostic_line"] != "ARCHIVE 42 0 14 16524520" or
            hashlib.sha256(PROGRAM.read_bytes()).hexdigest() !=
            manifest["stages"][0]["program_sha256"]):
        raise RuntimeError("ICON0 package does not match the fourteen-record layout")
    output = Path(tempfile.mkdtemp(prefix="icon-upgrade-guards-", dir=ROOT / ".build"))
    results = {}
    for label, address, old, new in (
            ("header_changed", 0x00FC3F98 + 43, 0x00, 0x01),
            ("target_occupied", 0x00FC14E8, 0xFF, 0x00)):
        flash = output / f"{label}.flash"
        shutil.copyfile(SOURCE, flash)
        mutated = bytearray(flash.read_bytes())
        offset = 16 + address
        if mutated[offset] != old:
            raise RuntimeError(f"{label}: fixture byte changed")
        mutated[offset] = new
        flash.write_bytes(mutated)
        sent = output / f"{label}.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
            str(PROGRAM), "ICON0", str(sent))
        before = flash.read_bytes()
        if before[16 + 0x380000:16 + 0x1000000] != \
                mutated[16 + 0x380000:16 + 0x1000000]:
            raise RuntimeError(f"{label}: transfer changed flash")
        screenshot = output / f"{label}.png"
        report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(sent),
                     "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screenshot))
        if ("resets: 0 " not in report or
                flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
                before[16 + 0x380000:16 + 0x1000000]):
            raise RuntimeError(f"{label}: refusal changed flash or reset the guest")
        results[label] = {"refused_without_flash_change": True,
                          "screenshot_sha256": hashlib.sha256(screenshot.read_bytes()).hexdigest()}
    result = {"cases": results, "scope": "synthetic emulator flash only",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
