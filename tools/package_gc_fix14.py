"""Package the exact-layout, seven-stage post-GC replacement for review."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT
from build_gc_fix14 import build
from build_gc_fix_postflight14 import build as build_postflight
from build_gc_fix_probe14 import build as build_old_probe


NAMES = ("GF0.py", "GF1.py", "GF2.py", "GF3.py", "GFR.py",
         "GFT.py", "GFH.py")


def package(source_flash: Path, output: Path) -> dict:
    output = output.resolve()
    scratch = Path(tempfile.mkdtemp(prefix="gc-fix14-package-", dir=ROOT / ".build"))
    manifest = build(source_flash, scratch)
    if (len(manifest["stages"]) != len(NAMES) or
            manifest["new_record_fnv1a32"] != "0x13123db4"):
        raise RuntimeError("replacement record or stage count changed")
    output.mkdir(parents=True, exist_ok=True)
    for stage, name in zip(manifest["stages"], NAMES):
        target = output / name
        if not target.exists():
            shutil.copyfile(stage["program"], target)
        if hashlib.sha256(target.read_bytes()).hexdigest() != stage["program_sha256"]:
            raise RuntimeError(f"packaged stage {name} changed")
        stage["program"] = str(target.relative_to(ROOT))
    old = build_old_probe(ROOT / "deliver/GcFixRecord14.py")
    post = build_postflight(ROOT / "deliver/GcFixPostflight14.py")
    span = ROOT / "deliver/ArchiveGcSdkSpan4140.py"
    manifest["preflight"] = {
        "span_program": str(span.relative_to(ROOT)),
        "span_sha256": hashlib.sha256(span.read_bytes()).hexdigest(),
        "span_expected_line": "ARCHIVE 42 0 14 16517352",
        "old_record_program": str(Path(old["program"]).relative_to(ROOT)),
        "old_record_sha256": old["program_sha256"],
        "old_record_expected_line": old["expected_line"],
    }
    manifest["postflight"] = {
        "program": str(Path(post["program"]).relative_to(ROOT)),
        "program_sha256": post["program_sha256"],
        "expected_line": post["expected_line"],
    }
    manifest["scope"] = ("emulator-validated exact-layout replacement; "
                         "hardware stages require preflight and one-at-a-time checks")
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_flash", type=Path)
    parser.add_argument("--output-dir", type=Path,
                        default=ROOT / "deliver/GcFix14")
    args = parser.parse_args()
    print(json.dumps(package(args.source_flash, args.output_dir), indent=2))
