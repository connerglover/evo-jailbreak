"""Check the compact PF0 readback probe before and after guest PF0."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from validate_archive_wrap import KEYS, run


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--last", action="store_true",
                        help="validate the PF3-only status probe")
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="pf0-status14-", dir=ROOT / ".build"))
    program = ROOT / ("deliver/Pf3Status14.py" if args.last else
                      "deliver/Pf0Status14.py")
    if args.last:
        retired = bytearray((ROOT / ".build/gc-fix14-q4ma8xm4/intermediate.flash").read_bytes())
        if retired[16 + 0x00FC1B38] != 0:
            raise RuntimeError("intermediate source is not retired GCBOOT")
        retired[16 + 0x00FC1B38] = 255
        ready = output / "pf3-ready.flash"
        ready.write_bytes(retired)
        cases = {"before": ROOT / ".build/post-gc-order-hypothesis/lower-appvar-variant.flash",
                 "after": ready}
    else:
        cases = {"before": ROOT / ".build/post-gc-order-hypothesis/lower-appvar-variant.flash",
                 "after": ROOT / ".build/pf0-cold-1lccytt0/working.flash"}
    results = {}
    for label, source in cases.items():
        flash = output / f"{label}.flash"
        shutil.copyfile(source, flash)
        original = flash.read_bytes()
        sent = output / f"{label}.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle),
            str(flash), str(program), "PFTHREE" if args.last else "PFZERO",
            str(sent))
        screen = output / f"{label}.png"
        report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(sent),
                     "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screen))
        if ("resets: 0 " not in report or
                flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
                original[16 + 0x380000:16 + 0x1000000]):
            raise RuntimeError(f"{label}: probe reset or changed flash")
        results[label] = {"guest_resets": 0, "flash_unchanged": True,
                          "screen_sha256": hashlib.sha256(screen.read_bytes()).hexdigest()}
    summary = {"cases": results, "evidence_dir": str(output),
               "scope": "read-only compact PF0 probe in two emulator states"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
