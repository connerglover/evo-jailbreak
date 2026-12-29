"""Exercise the packaged read-only GCFIXB status probe at interrupted stages."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_gc_boot_record import build as build_record
from validate_archive_wrap import KEYS, run


START = 0x00FBE8BC
EXPECTED_SCREENS = {
    "initial": "0a4673a70019bb3bcc4e07600e9d7c23837427baa0c7db1508d0fc134c37a7cb",
    "after-gb0": "d667bd058926a8344b14acfc6e5346ec8a14f42c7bcb6f0c731c260c9b4645dc",
    "partial-gb1": "7ecb0608542ac4a1783dbe90b2e99aca4731b5f13841ec85a60d3258c168077c",
    "after-gb1": "00f5c11f5a51b40d776d03d6273a515ca1d8b7746db52d643c59ebcd696cac0f",
    "final": "3b4855f73816635b4e3de1bda854f4d945272cd723c4389062229778fc9274b7",
}


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="gc-home-fix15-status-",
                                    dir=ROOT / ".build"))
    data, _, _ = build_record(output / "record", runner=True, restore_15=True)
    data = bytearray(data)
    data[20:28] = b"GCFIXB\0\0"
    original = ROOT / ".build/gc-fix14-q4ma8xm4/working.flash"
    final = ROOT / ".build/gc-fix14-tcng4mv1/working.flash"
    program = ROOT / "deliver/GcHomeFix15/GBSTAT.py"
    cases = (("initial", original, 0),
             ("after-gb0", original, 1024),
             ("partial-gb1", original, 1028),
             ("after-gb1", original, 2048),
             ("final", final, None))
    results = {}
    for label, source, prefix in cases:
        flash = output / f"{label}.flash"
        shutil.copyfile(source, flash)
        if prefix is not None:
            image = bytearray(flash.read_bytes())
            if image[16 + START:16 + START + prefix] != b"\xff" * prefix:
                raise RuntimeError(f"{label}: target is not erased")
            image[16 + START:16 + START + prefix] = data[:prefix]
            flash.write_bytes(image)
        before = flash.read_bytes()
        sent = output / f"{label}-sent.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle),
            str(flash), str(program), "GBSTAT", str(sent))
        if flash.read_bytes()[16 + 0x380000:16 + 0x1000000] != \
                before[16 + 0x380000:16 + 0x1000000]:
            raise RuntimeError(f"{label}: transfer changed flash")
        screen = output / f"{label}.png"
        report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(sent),
                     "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screen))
        digest = hashlib.sha256(screen.read_bytes()).hexdigest()
        if ("resets: 0 " not in report or digest != EXPECTED_SCREENS[label] or
                flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
                before[16 + 0x380000:16 + 0x1000000]):
            raise RuntimeError(f"{label}: status probe reset or changed flash")
        results[label] = {"guest_resets": 0,
                          "flash_unchanged": True,
                          "screen_sha256": digest,
                          "screenshot": str(screen)}
    summary = {"cases": results,
               "scope": "read-only probe on disposable staged emulator Archive fixtures",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
