"""Publish the emulator-validated GC migration candidate with short filenames."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT
from build_gc_upgrade16 import build
from build_gc_preflight16 import build as build_header_probe
from build_gc_postflight16 import build as build_postflight_probe
from build_gc_stage_status16 import build as build_stage_status_probe
from build_archive_layout_probe import build as build_span_probe


NAMES = ("GC0.py", "GC1.py", "GC2.py", "GCH.py", "GCR.py")


def package(output: Path) -> dict:
    scratch = Path(tempfile.mkdtemp(prefix="gc-upgrade16-package-", dir=ROOT / ".build"))
    manifest = build(scratch)
    if len(manifest["stages"]) != len(NAMES):
        raise RuntimeError("GC upgrade stage count changed")
    output.mkdir(parents=True, exist_ok=True)
    for stage, name in zip(manifest["stages"], NAMES):
        source = Path(stage["program"])
        target = output / name
        shutil.copyfile(source, target)
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        if digest != stage["program_sha256"]:
            raise RuntimeError(f"packaged stage {name} changed")
        stage["program"] = str(target.relative_to(ROOT))
    span = ROOT / "deliver/ArchiveGcSpan3116.py"
    header_probe = ROOT / "deliver/GcPreflight16.py"
    build_span_probe(span, holder_size=2516)
    header_info = build_header_probe(header_probe)
    manifest["preflight"] = {
        "archive_span_program": str(span.relative_to(ROOT)),
        "archive_span_sha256": hashlib.sha256(span.read_bytes()).hexdigest(),
        "archive_span_expected_line": "ARCHIVE 42 0 16 16519824",
        "header_program": str(header_probe.relative_to(ROOT)),
        "header_sha256": header_info["program_sha256"],
        "header_expected_line": "GCHEAD 42 OK",
    }
    data_hash_probe = ROOT / "deliver/ArchiveDataHashes.py"
    manifest["preflight"]["data_hash_program"] = str(data_hash_probe.relative_to(ROOT))
    manifest["preflight"]["data_hash_sha256"] = hashlib.sha256(
        data_hash_probe.read_bytes()).hexdigest()
    manifest["preflight"]["data_hash_expected_lines"] = [
        "HASHES 42 0 16 16519824", "EVHAA 35 0xeae2dcc1"]
    stage_status = ROOT / "deliver/GcStageStatus16.py"
    stage_status_info = build_stage_status_probe(stage_status)
    manifest["stage_status"] = {
        "program": str(stage_status.relative_to(ROOT)),
        "program_sha256": stage_status_info["program_sha256"],
        "erased_expected_lines": ["GCSTAGE 42 0 0 0 0", "OLD 255 255 255"],
        "installed_expected_lines": ["GCSTAGE 42 1 1 1 1", "OLD 0 0 0"],
        "status_meaning": {"0": "erased", "1": "complete", "2": "partial or other"},
    }
    post = ROOT / "deliver/GcPostflight16.py"
    post_info = build_postflight_probe(post)
    manifest["postflight"] = {
        "program": str(post.relative_to(ROOT)),
        "program_sha256": post_info["program_sha256"],
        "expected_line": f"GCPOST 42 OK {post_info['record_fnv1a32']} 0 0 0",
    }
    manifest["scope"] = ("emulator-validated candidate for one 16-record layout; "
                         "hardware preflight and controlled validation pending")
    destination = output / "manifest.json"
    destination.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path,
                        default=ROOT / "deliver/GcUpgrade16")
    args = parser.parse_args()
    print(json.dumps(package(args.output_dir.resolve()), indent=2))
