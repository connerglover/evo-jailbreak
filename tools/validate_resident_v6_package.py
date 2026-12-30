"""Check the local v6 package, reproducibility, and a corrupt ZIP refusal."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import zipfile

from audit_launcher_registry import ROOT
from materialize_resident_v6 import verify_local, verify_zip
from rebuild_resident_v6 import verify as verify_build
from run_resident_bundle_usb import PACKAGES as BUNDLE_PROFILES, check_package
from run_resident_distinct_usb import PACKAGES as STAGE_PROFILES, load_package


BUILD_A = ROOT / ".build/resident-v6-eager-candidate-resumable"
BUILD_B = ROOT / ".build/resident-v6-eager-candidate-resumable-b"
ZIP = ROOT / ".build/evo-sdk-release-v6-candidate.zip"


def main() -> None:
    first = json.loads((BUILD_A / "candidate/manifest.json").read_text())
    second = json.loads((BUILD_B / "candidate/manifest.json").read_text())
    verify_build(BUILD_B)
    local, archive = verify_local(), verify_zip(ZIP)
    if (len(first["stages"]) != 41 or len(second["stages"]) != 41 or
            [(s["index"], s["program_sha256"]) for s in first["stages"]] !=
            [(s["index"], s["program_sha256"]) for s in second["stages"]]):
        raise RuntimeError("independent stage builds differ")
    for name in ("GCFIXD.data.bin", "GCFIXD.header.bin",
                 "bundle/GCFIXC.data.bin", "bundle/GCFIXC.header.bin"):
        if ((BUILD_A / "candidate" / name).read_bytes() !=
                (BUILD_B / "candidate" / name).read_bytes()):
            raise RuntimeError(f"independent record builds differ: {name}")
    if (STAGE_PROFILES["resident-distinct-postgc-candidate-v6"].get(
            "hardware_enabled") is not False or
            BUNDLE_PROFILES["resident-bundle-usb-v6"].get(
                "hardware_enabled") is not False):
        raise RuntimeError("v6 hardware transfer gate is open")
    with tempfile.TemporaryDirectory(prefix="v6-corrupt-", dir=ROOT / ".build") as tmp:
        extracted = Path(tmp) / "extracted"
        with zipfile.ZipFile(ZIP) as source:
            source.extractall(extracted)
        unpacked_stage = extracted / ".build/resident-distinct-postgc-candidate-v6"
        unpacked_bundle = extracted / ".build/resident-bundle-usb-v6"
        _, _, unpacked_order = load_package(unpacked_stage)
        check_package(unpacked_bundle)
        if len(unpacked_order) != 41:
            raise RuntimeError("relocated ZIP lost stage order")
        damaged = Path(tmp) / "damaged.zip"
        target = ".build/resident-distinct-postgc-candidate-v6/stage-00-data.py"
        with zipfile.ZipFile(ZIP) as original, zipfile.ZipFile(
                damaged, "w", compression=zipfile.ZIP_DEFLATED) as changed:
            for name in original.namelist():
                data = original.read(name)
                if name == target:
                    data = data[:-1] + bytes([data[-1] ^ 1])
                changed.writestr(name, data)
        try:
            verify_zip(damaged)
        except RuntimeError as exc:
            if target not in str(exc):
                raise RuntimeError("corrupt ZIP failed for the wrong reason") from exc
        else:
            raise RuntimeError("corrupt stage passed ZIP verification")
    summary = {"independent_builds_match": True,
               "stage_count": local["stages"], "package_files": local["files"],
               "zip_sha256": archive["sha256"],
               "corrupt_stage_rejected": True,
               "relocated_zip_verified": True,
               "hardware_transfer_disabled": True,
               "scope": "offline package and disposable emulator artifacts"}
    output = ROOT / ".build/resident-v6-package-validation.json"
    output.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
