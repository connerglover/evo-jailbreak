"""Check GCCPOST on completed and pre-bundle disposable emulator images."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from validate_archive_wrap import KEYS, run


PROGRAM = ROOT / "deliver/GCCPOST.py"
INSTALLED = ROOT / ".build/resident-bundle-wrappers-4yeuj4cb/working.flash"
PREINSTALL = ROOT / ".build/guest-resident-upgrade-ta8aqbsi/working.flash"
EXPECTED = {"installed": "902fbcbc2401df25f5a42ab661dc80347fac26305053b7b72da1dfa6c9985f75",
            "preinstall": "d375c84f0616bae223e0dbc0824e4b9ac9b06afa25a65008e325ccb69ee9d2b9",
            "damaged": "d375c84f0616bae223e0dbc0824e4b9ac9b06afa25a65008e325ccb69ee9d2b9"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--program", type=Path, default=PROGRAM)
    parser.add_argument("--installed", type=Path, default=INSTALLED)
    parser.add_argument("--preinstall", type=Path, default=PREINSTALL)
    parser.add_argument("--record-name", default="GCFIXC")
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="resident-bundle-postflight-",
                                   dir=ROOT / ".build"))
    screens = {}
    for label, source in (("installed", args.installed),
                          ("preinstall", args.preinstall),
                          ("damaged", args.installed)):
        original = bytearray(source.read_bytes())
        if label == "damaged":
            found = [e for e in entries(original)
                     if e.name == args.record_name and e.status == 255]
            if len(found) != 1:
                raise RuntimeError(f"damaged control lacks completed {args.record_name}")
            original[16 + found[0].data + found[0].length - 1] ^= 1
        original = bytes(original)
        flash = output / f"{label}.flash"
        flash.write_bytes(original)
        state = output / f"{label}.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle),
            str(flash), str(args.program), "GCCPOST", str(state))
        screen = output / f"{label}.png"
        report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(state),
                     "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screen))
        if ("resets: 0 " not in report or
                flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
                original[16 + 0x380000:16 + 0x1000000]):
            raise RuntimeError(f"{label} postflight reset or changed flash")
        screens[label] = hashlib.sha256(screen.read_bytes()).hexdigest()
        if screens[label] != EXPECTED[label]:
            raise RuntimeError(f"{label} postflight screen differs")
    result = {"output": str(output), "screens": screens,
              "archive_and_signed_images_unchanged": True,
              "scope": "disposable emulator only"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
