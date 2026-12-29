"""Validate read-only preflight and postflight scripts on emulator fixtures."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from probe_current_icon_gc import SOURCE, records
from validate_archive_wrap import KEYS, run


SCREENS = {
    "span": "12d0365c4c0c2a3ad96e15a2db089ec26e00d2ff21d30f66d75dff13c3ae0161",
    "headers": "f5fbafbce8abaa675d4cce39224393036c237da542adf7261297aacfc4d3e8ac",
    "post": "4897d3fbb4da1ca0a2f5bc3e07ce9a2c4f2b0640779ed61da729652fe84e0b24",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installed_flash", type=Path,
                        help="guest-installed GCBOOT flash before GarbageCollect")
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    audit(bundle)
    installed = args.installed_flash.resolve()
    archive = records(installed.read_bytes())
    if (archive["GCBOOT"]["status"] != 255 or
            any(archive[name]["status"] != 0
                for name in ("BOOTMARK", "BOOTEVCA", "BOOTICON"))):
        parser.error("installed flash is not the post-migration, pre-GC layout")
    manifest = json.loads((ROOT / "deliver/GcUpgrade16/manifest.json").read_text())
    cases = (
        ("span", "ARCHGC", SOURCE, ROOT / manifest["preflight"]["archive_span_program"],
         manifest["preflight"]["archive_span_sha256"]),
        ("headers", "GCPREF", SOURCE, ROOT / manifest["preflight"]["header_program"],
         manifest["preflight"]["header_sha256"]),
        ("post", "GCPOST", installed, ROOT / manifest["postflight"]["program"],
         manifest["postflight"]["program_sha256"]),
    )
    output = Path(tempfile.mkdtemp(prefix="gc-probes16-", dir=ROOT / ".build"))
    results = {}
    for label, name, source, program, expected_program_hash in cases:
        if hashlib.sha256(program.read_bytes()).hexdigest() != expected_program_hash:
            raise RuntimeError(f"{label}: packaged read-only program changed")
        flash = output / f"{label}.flash"
        shutil.copyfile(source, flash)
        before = flash.read_bytes()
        sent = output / f"{label}-sent.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle),
            str(flash), str(program), name, str(sent))
        screen = output / f"{label}.png"
        report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(sent),
                     "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screen))
        screenshot_hash = hashlib.sha256(screen.read_bytes()).hexdigest()
        if ("resets: 0 " not in report or screenshot_hash != SCREENS[label] or
                flash.read_bytes()[16 + 0x680000:16 + 0x1000000] !=
                before[16 + 0x680000:16 + 0x1000000]):
            raise RuntimeError(f"{label}: wrong output, guest reset, or Archive mutation")
        results[label] = {"screenshot_sha256": screenshot_hash,
                          "archive_unchanged": True}
    summary = {"cases": results, "scope": "synthetic emulator flash only",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
