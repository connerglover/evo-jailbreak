"""Check a resident stage controller against relocated, pinned package files."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT
from run_resident_bundle_usb import PACKAGE as BUNDLE_PACKAGE, check_package, wrapper_file
from run_resident_distinct_usb import PACKAGE, load_package, stage_file


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stages", type=Path, default=PACKAGE)
    parser.add_argument("--bundle", type=Path, default=BUNDLE_PACKAGE)
    args = parser.parse_args()
    output = Path(tempfile.mkdtemp(prefix="resident-package-path-", dir=ROOT / ".build"))
    moved = output / "moved"
    relocated = moved / args.stages.name
    shutil.copytree(args.stages, relocated)
    bundle = moved / args.bundle.name
    shutil.copytree(args.bundle, bundle)
    manifest, stages, order = load_package(relocated)
    bundle_manifest, _ = check_package(bundle)
    if len(order) != 41 or len(stages) != 41:
        raise RuntimeError("relocated package stage count changed")
    if len(bundle_manifest["records"]) != 5:
        raise RuntimeError("relocated bundle record count changed")
    if stage_file(relocated, stages[0]["program"]) != relocated / "stage-00-data.py":
        raise RuntimeError("stage did not resolve in relocated package")
    refused = []
    for declared in ("../stage-00-data.py",
                     f".build/{args.stages.name}/../stage-00-data.py"):
        try:
            stage_file(relocated, declared)
        except RuntimeError:
            refused.append(declared)
        else:
            raise RuntimeError("unsafe manifest path was accepted")
    for declared in ("../EVSA.8py2", f".build/{args.bundle.name}/../EVSA.8py2"):
        try:
            wrapper_file(bundle, declared)
        except RuntimeError:
            refused.append(declared)
        else:
            raise RuntimeError("unsafe wrapper path was accepted")
    stage = stage_file(relocated, stages[0]["program"])
    original_stage = stage.read_bytes()
    stage.write_bytes(original_stage + b"#changed\n")
    try:
        load_package(relocated)
    except RuntimeError as exc:
        if "hash changed" not in str(exc):
            raise
    else:
        raise RuntimeError("changed relocated stage was accepted")
    stage.write_bytes(original_stage)
    load_package(relocated)
    wrapper = wrapper_file(bundle, bundle_manifest["records"][0]["wrapper"])
    original = wrapper.read_bytes()
    wrapper.write_bytes(original[:-1] + bytes((original[-1] ^ 1,)))
    try:
        check_package(bundle)
    except RuntimeError as exc:
        if "wrapper differs" not in str(exc):
            raise
    else:
        raise RuntimeError("changed relocated wrapper was accepted")
    result = {"relocated_stage_count": len(order),
              "manifest_target": manifest["target_name"],
              "unsafe_paths_refused": len(refused),
              "modified_stage_refused": True, "modified_wrapper_refused": True,
              "scope": "offline files only; no USB or calculator access",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
