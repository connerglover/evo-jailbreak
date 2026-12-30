"""Check v7 build reproducibility, ZIP relocation, and corrupt-file refusal."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile
import zipfile

from audit_launcher_registry import ROOT
from build_resident_v7 import V6_PACKAGE_SHA256, verify as verify_build
from materialize_resident_v7 import (
    BUNDLE_NAME, STAGE_NAME, verify_local, verify_zip,
)


BUILD_A = ROOT / ".build/resident-v7-source-a"
BUILD_B = ROOT / ".build/resident-v7-source-b"
ZIP = ROOT / ".build/evo-sdk-release-v7-candidate.zip"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    first = json.loads((BUILD_A / "v7-index.json").read_text(encoding="utf-8"))
    second = json.loads((BUILD_B / "v7-index.json").read_text(encoding="utf-8"))
    verify_build(BUILD_A)
    verify_build(BUILD_B)
    if first != second or len(first["artifacts"]) < 50:
        raise RuntimeError("independent v7 source builds differ")
    local, archive = verify_local(), verify_zip(ZIP)
    if digest((ROOT / ".build/evo-sdk-release-v6-candidate.zip").read_bytes()) != \
            V6_PACKAGE_SHA256:
        raise RuntimeError("immutable v6 baseline ZIP changed")
    with tempfile.TemporaryDirectory(prefix="v7-package-check-", dir=ROOT / ".build") as tmp:
        relocated = Path(tmp) / "relocated"
        with zipfile.ZipFile(ZIP) as source:
            source.extractall(relocated)
        stage = json.loads((relocated / ".build" / STAGE_NAME / "manifest.json").read_text())
        bundle = json.loads((relocated / ".build" / BUNDLE_NAME / "manifest.json").read_text())
        if (len(stage["stages"]) != 41 or
                bundle["transfer_order"] != ["EVCKPA", "EVSB", "EVSC", "EVSD", "EVSA"]):
            raise RuntimeError("relocated v7 stage or wrapper manifest changed")
        for item in stage["stages"]:
            if digest((relocated / item["program"]).read_bytes()) != item["program_sha256"]:
                raise RuntimeError(f"relocated stage {item['index']} changed")
        for item in bundle["records"]:
            if digest((relocated / item["wrapper"]).read_bytes()) != item["wrapper_sha256"]:
                raise RuntimeError(f"relocated wrapper {item['name']} changed")
        damaged = Path(tmp) / "damaged.zip"
        target = f".build/{STAGE_NAME}/stage-00-data.py"
        with zipfile.ZipFile(ZIP) as original, zipfile.ZipFile(
                damaged, "w", compression=zipfile.ZIP_DEFLATED) as changed:
            for name in original.namelist():
                data = original.read(name)
                if name == target:
                    data = data[:-1] + bytes((data[-1] ^ 1,))
                changed.writestr(name, data)
        try:
            verify_zip(damaged)
        except RuntimeError as exc:
            if target not in str(exc):
                raise RuntimeError("corrupt ZIP failed at the wrong file") from exc
        else:
            raise RuntimeError("corrupt stage passed v7 ZIP verification")
    summary = {"independent_source_builds_match": True,
               "stage_count": local["stages"], "package_files": local["files"],
               "zip_sha256": archive["sha256"], "relocated_zip_verified": True,
               "corrupt_stage_rejected": True, "v6_baseline_unchanged": True,
               "hardware_modes_available": False,
               "scope": "offline package and disposable emulator artifacts"}
    output = ROOT / ".build/resident-v7-package-validation.json"
    output.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
