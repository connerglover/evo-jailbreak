"""Run the packaged GCFIXB read-only probes in disposable guest flash."""

from __future__ import annotations

import hashlib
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
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="gc-home-fix15-probes-",
                                    dir=ROOT / ".build"))
    package = ROOT / "deliver/GcHomeFix15"
    preinstall = ROOT / ".build/gc-fix14-q4ma8xm4/working.flash"
    installed = ROOT / ".build/gc-fix14-tcng4mv1/working.flash"
    cases = (
        ("span-ready", preinstall, "GBSPAN.py", None),
        ("span-occupied", preinstall, "GBSPAN.py", 0x00FBF8BC - 2000),
        ("old-ready", preinstall, "GBOLD.py", None),
        ("old-retired", preinstall, "GBOLD.py", 0x00FC08E8 + 4),
        ("post-ready", installed, "GBPOST.py", None),
        ("post-before-install", preinstall, "GBPOST.py", None),
    )
    expected_screens = {
        "span-ready": "28215d010e8ed2f1f726de4df2510eed39c2176d33568c22121e61f597895d51",
        "span-occupied": "a99a6a175558d8b575ec650d58d4cd9bafca266b270c8c3ab034d0f85058756f",
        "old-ready": "5f4f798c418409b446ca3cd77b112671308a9120711916de496f0a312fbe0c9a",
        "old-retired": "605468e68b6187a091a62e3a926ebdbd87203d0b5411df29995003b471b63946",
        "post-ready": "8dc511ad797f69636e5ce78d3b067217499df92215326d5e4463c4ef38c3c8df",
        "post-before-install": "a3506454077612dd6d85a77513c472a089e684cba4bdb458e0b3a8c74772f880",
    }
    results = {}
    for label, source, name, patched_address in cases:
        flash = output / f"{label}.flash"
        shutil.copyfile(source, flash)
        if patched_address is not None:
            image = bytearray(flash.read_bytes())
            if image[16 + patched_address] != 255:
                raise RuntimeError(f"{label}: control byte was not erased/active")
            image[16 + patched_address] = 0
            flash.write_bytes(image)
        before = flash.read_bytes()
        sent = output / f"{label}-sent.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle),
            str(flash), str(package / name), name[:-3].upper(), str(sent))
        if flash.read_bytes()[16 + 0x380000:16 + 0x1000000] != \
                before[16 + 0x380000:16 + 0x1000000]:
            raise RuntimeError(f"{label}: transfer changed Archive or signed images")
        screen = output / f"{label}.png"
        report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(sent),
                     "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screen))
        after = flash.read_bytes()
        if ("resets: 0 " not in report or
                after[16 + 0x380000:16 + 0x1000000] !=
                before[16 + 0x380000:16 + 0x1000000]):
            raise RuntimeError(f"{label}: read-only probe reset or changed flash")
        digest = hashlib.sha256(screen.read_bytes()).hexdigest()
        if label in expected_screens and digest != expected_screens[label]:
            raise RuntimeError(f"{label}: probe output screen changed")
        results[label] = {
            "guest_resets": 0,
            "archive_and_signed_images_unchanged": True,
            "screen_sha256": digest,
            "screenshot": str(screen),
        }
    summary = {"cases": results,
               "scope": "packaged read-only probes on disposable emulator flash",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
