"""Check the v4 stage controller against a relocated, integrity-checked package."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT
from run_resident_bundle_usb import PACKAGE as BUNDLE_PACKAGE, check_package, wrapper_file
from run_resident_distinct_usb import PACKAGE, load_package, stage_file


def main() -> None:
    output = Path(tempfile.mkdtemp(prefix="resident-package-path-", dir=ROOT / ".build"))
    moved = output / "moved"
    relocated = moved / "resident-distinct-postgc-candidate-v4"
    shutil.copytree(PACKAGE, relocated)
    bundle = moved / "resident-bundle-usb-v4"
    shutil.copytree(BUNDLE_PACKAGE, bundle)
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
                     ".build/resident-distinct-postgc-candidate-v4/../stage-00-data.py"):
        try:
            stage_file(relocated, declared)
        except RuntimeError:
            refused.append(declared)
        else:
            raise RuntimeError("unsafe manifest path was accepted")
    for declared in ("../EVSA.8py2", ".build/resident-bundle-usb-v4/../EVSA.8py2"):
        try:
            wrapper_file(bundle, declared)
        except RuntimeError:
            refused.append(declared)
        else:
            raise RuntimeError("unsafe wrapper path was accepted")
    stage = stage_file(relocated, stages[0]["program"])
    stage.write_bytes(stage.read_bytes() + b"#changed\n")
    try:
        load_package(relocated)
    except RuntimeError as exc:
        if "hash changed" not in str(exc):
            raise
    else:
        raise RuntimeError("changed relocated stage was accepted")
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
