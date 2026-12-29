"""Package the scanned physical-order GCFIXA stages separately from old GF."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT
from build_gc_fix14 import build
from build_gc_fix_physical14 import PHYSICAL_LAYOUT
from build_gc_fix_postflight14 import build as build_postflight


NAMES = ("PF0.py", "PF1.py", "PF2.py", "PF3.py", "PFR.py",
         "PFT.py", "PFH.py")


def package(source_flash: Path, output: Path) -> dict:
    output = output.resolve()
    scratch = Path(tempfile.mkdtemp(prefix="gc-fix-physical-package-",
                                    dir=ROOT / ".build"))
    manifest = build(source_flash.resolve(), scratch, PHYSICAL_LAYOUT)
    if (len(manifest["stages"]) != len(NAMES) or
            manifest["old_record_vma"] != "0x00fc1b34" or
            manifest["new_record_fnv1a32"] != "0x13123db4"):
        raise RuntimeError("physical-order replacement metadata changed")
    output.mkdir(parents=True, exist_ok=True)
    for stage, name in zip(manifest["stages"], NAMES, strict=True):
        target = output / name
        if not target.exists():
            shutil.copyfile(stage["program"], target)
        if hashlib.sha256(target.read_bytes()).hexdigest() != stage["program_sha256"]:
            raise RuntimeError(f"packaged stage {name} changed")
        stage["program"] = str(target.relative_to(ROOT))
    post = build_postflight(ROOT / "deliver/GcFixPhysicalPostflight14.py",
                            PHYSICAL_LAYOUT.old_header)
    preflight = []
    for name, expected in (
        ("ArchiveGcSdkSpan4140.py", "ARCHIVE 42 0 14 16517352"),
        ("GcFind14.py", "GCFIND 42 14 16522036 4096"),
        ("GcActual14.py", "GCACTUAL 42 0x352395f6 0x666d743f"),
    ):
        path = ROOT / "deliver" / name
        preflight.append({"program": str(path.relative_to(ROOT)),
                          "program_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                          "expected_line": expected})
    manifest["preflight"] = preflight
    manifest["postflight"] = {
        "program": str(Path(post["program"]).relative_to(ROOT)),
        "program_sha256": post["program_sha256"],
        "expected_line": post["expected_line"],
    }
    status = ROOT / "deliver/GcFixPhysicalStageStatus14.py"
    manifest["stage_status"] = {
        "program": str(status.relative_to(ROOT)),
        "program_sha256": hashlib.sha256(status.read_bytes()).hexdigest(),
        "scope": "optional read-only interrupted-stage diagnosis",
    }
    first = ROOT / "deliver/Pf0Status14.py"
    manifest["first_stage_status"] = {
        "program": str(first.relative_to(ROOT)),
        "program_sha256": hashlib.sha256(first.read_bytes()).hexdigest(),
        "expected_after_pf0": "PFZERO 42 1 255",
    }
    fourth = ROOT / "deliver/Pf3Status14.py"
    manifest["fourth_stage_status"] = {
        "program": str(fourth.relative_to(ROOT)),
        "program_sha256": hashlib.sha256(fourth.read_bytes()).hexdigest(),
        "expected_after_pf3": "PFTHREE 42 1 255",
    }
    finder = ROOT / "deliver/GcFixFind14.py"
    manifest["active_record_finder"] = {
        "program": str(finder.relative_to(ROOT)),
        "program_sha256": hashlib.sha256(finder.read_bytes()).hexdigest(),
        "scope": "read-only location check before and after compaction",
    }
    manifest["lower_appvar"] = {
        "header_vma": "0x00fc0b08",
        "length": 500,
        "payload": "preserved; no equality to reconstructed emulator payload required",
    }
    manifest["scope"] = ("guest-emulator validated against reordered Archive; "
                         "physical stages remain untested")
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_flash", type=Path)
    parser.add_argument("--output-dir", type=Path,
                        default=ROOT / "deliver/GcFixPhysical14")
    args = parser.parse_args()
    print(json.dumps(package(args.source_flash, args.output_dir), indent=2))
