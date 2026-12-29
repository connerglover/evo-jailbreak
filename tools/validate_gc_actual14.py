"""Test the physical-address GCBOOT probe and its wrong-layout guard in emulator."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_gc_actual14 import build as build_actual
from build_gc_map14 import build as build_map
from validate_archive_wrap import KEYS, run


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--map", action="store_true",
                        help="validate the five-header map probe instead")
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="gc-actual14-", dir=ROOT / ".build"))
    name = "GCMAP" if args.map else "GCACTUAL"
    program = output / f"{name}.py"
    manifest = (build_map if args.map else build_actual)(program)
    cases = {
        "reordered": ROOT / ".build/post-gc-order-hypothesis/working.flash",
        "wrong_order": ROOT / ".build/post-gc-fixture-7qagsecs/working.flash",
    }
    results = {}
    for label, source in cases.items():
        flash = output / f"{label}.flash"
        shutil.copyfile(source, flash)
        before = flash.read_bytes()
        sent = output / f"{label}.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle),
            str(flash), str(program), name, str(sent))
        screenshot = output / f"{label}.png"
        report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(sent),
                     "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screenshot))
        after = flash.read_bytes()
        if ("resets: 0 " not in report or
                after[16 + 0x380000:16 + 0x1000000] !=
                before[16 + 0x380000:16 + 0x1000000]):
            raise RuntimeError(f"{label}: probe reset or changed signed images / Archive")
        results[label] = {"screenshot_sha256":
                          hashlib.sha256(screenshot.read_bytes()).hexdigest(),
                          "flash_unchanged": True}
    summary = {"program_sha256": manifest["program_sha256"],
               "hypothesis_expected": manifest.get("hypothesis_expected_line") or
                                      manifest["hypothesis_expected_lines"],
               "cases": results, "evidence_dir": str(output),
               "scope": "emulator reconstruction and wrong-layout control"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
