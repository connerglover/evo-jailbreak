"""Exercise the measured resident postflight on installed and old emulator flash."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT, audit
from build_resident_postflight import build
from validate_archive_wrap import KEYS, run


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--installed", type=Path, required=True)
    parser.add_argument("--preinstall", type=Path, required=True)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="resident-postflight-", dir=ROOT / ".build"))
    program = output / "GCDPOST.py"
    probe = build(program, args.package)
    result = {"output": str(output), "probe": probe, "cases": {}}
    for label, source in (("installed", args.installed),
                          ("preinstall", args.preinstall)):
        before = source.read_bytes()
        flash = output / f"{label}.flash"
        flash.write_bytes(before)
        sent = output / f"{label}.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle),
            str(flash), str(program), "GCDPOST", str(sent))
        screen = output / f"{label}.png"
        report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(sent),
                     "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screen))
        if ("resets: 0 " not in report or
                flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
                before[16 + 0x380000:16 + 0x1000000]):
            raise RuntimeError(f"{label} postflight reset or changed flash")
        result["cases"][label] = {
            "screen_sha256": hashlib.sha256(screen.read_bytes()).hexdigest(),
            "archive_and_signed_images_unchanged": True, "guest_resets": 0}
    if (result["cases"]["installed"]["screen_sha256"] ==
            result["cases"]["preinstall"]["screen_sha256"]):
        raise RuntimeError("postflight did not distinguish installed and old layout")
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
