"""Package the guarded 16-record GCBOOT plus EVOP runner candidate."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT
from build_archive_layout_probe import build as build_span_probe
from build_gc_postflight16 import build as build_postflight_probe
from build_gc_preflight16 import build as build_header_probe
from build_gc_stage_status16 import build as build_stage_probe
from build_gc_upgrade16 import build as build_upgrade


NAMES = ("GC0.py", "GC1.py", "GC2.py", "GC3.py", "GCH.py", "GCR.py")


def package(output: Path) -> dict:
    scratch = Path(tempfile.mkdtemp(prefix="gc-sdk16-package-", dir=ROOT / ".build"))
    manifest = build_upgrade(scratch, runner=True)
    if len(manifest["stages"]) != len(NAMES):
        raise RuntimeError("runner migration stage count changed")
    output.mkdir(parents=True, exist_ok=True)
    for stage, name in zip(manifest["stages"], NAMES):
        target = output / name
        shutil.copyfile(stage["program"], target)
        if hashlib.sha256(target.read_bytes()).hexdigest() != stage["program_sha256"]:
            raise RuntimeError(f"packaged stage {name} changed")
        stage["program"] = str(target.relative_to(ROOT))
    span = ROOT / "deliver/ArchiveGcSdkSpan4140.py"
    build_span_probe(span, holder_size=3540)
    header = ROOT / "deliver/GcPreflight16.py"
    header_info = build_header_probe(header)
    data_hash = ROOT / "deliver/ArchiveDataHashes.py"
    manifest["preflight"] = {
        "archive_span_program": str(span.relative_to(ROOT)),
        "archive_span_sha256": hashlib.sha256(span.read_bytes()).hexdigest(),
        "archive_span_expected_line": "ARCHIVE 42 0 16 16519824",
        "header_program": str(header.relative_to(ROOT)),
        "header_sha256": header_info["program_sha256"],
        "header_expected_line": "GCHEAD 42 OK",
        "data_hash_program": str(data_hash.relative_to(ROOT)),
        "data_hash_sha256": hashlib.sha256(data_hash.read_bytes()).hexdigest(),
        "data_hash_expected_lines": ["HASHES 42 0 16 16519824",
                                     "EVHAA 35 0xeae2dcc1"],
    }
    status = ROOT / "deliver/GcSdkStageStatus16.py"
    status_info = build_stage_probe(status, runner=True)
    manifest["stage_status"] = {
        "program": str(status.relative_to(ROOT)),
        "program_sha256": status_info["program_sha256"],
        "erased_expected_lines": ["GCSTAGE 42 0 0 0 0 0", "OLD 255 255 255"],
        "installed_expected_lines": ["GCSTAGE 42 1 1 1 1 1", "OLD 0 0 0"],
        "status_meaning": {"0": "erased", "1": "complete", "2": "partial or other"},
    }
    post = ROOT / "deliver/GcSdkPostflight16.py"
    post_info = build_postflight_probe(post, runner=True)
    manifest["postflight"] = {
        "program": str(post.relative_to(ROOT)),
        "program_sha256": post_info["program_sha256"],
        "expected_line": f"GCPOST 42 OK {post_info['record_fnv1a32']} 0 0 0",
    }
    manifest["scope"] = ("emulator candidate for the exact 16-record layout; "
                         "hardware preflight and controlled validation pending")
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


if __name__ == "__main__":
    print(json.dumps(package(ROOT / "deliver/GcSdk16"), indent=2))
