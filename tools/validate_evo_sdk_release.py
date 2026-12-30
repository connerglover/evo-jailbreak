"""Recheck a local SDK release after extracting it into a clean directory."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
import zipfile

import run_resident_bundle_usb as bundle_usb
import run_resident_distinct_usb as stage_usb
from package_evo_sdk_release import DEFAULT_OUTPUT, pack, verify


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    package = args.package
    verified = verify(package)
    version = verified["version"]
    with tempfile.TemporaryDirectory(prefix="evo-sdk-release-check-") as directory:
        root = Path(directory)
        repeated = root / "repeated.zip"
        pack(repeated, version=version)
        if repeated.read_bytes() != package.read_bytes():
            raise RuntimeError("release bytes changed on a repeated build")
        with zipfile.ZipFile(package) as archive:
            for name in archive.namelist():
                destination = root / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(archive.read(name))
        damaged = root / "damaged.zip"
        with zipfile.ZipFile(package) as source, zipfile.ZipFile(damaged, "w") as target:
            for name in source.namelist():
                data = source.read(name)
                if name.endswith("stage-00-data.py"):
                    data += b"# changed\n"
                target.writestr(name, data)
        try:
            verify(damaged)
        except RuntimeError as exc:
            if "release file differs" not in str(exc):
                raise
        else:
            raise RuntimeError("damaged release was accepted")
        altered_reference = root / "altered-reference.png"
        altered_reference.write_bytes(b"not the pinned screen")
        class NoUsb:
            def call(self, *args):
                raise RuntimeError("hardware was contacted before screen check")
        with patch.object(stage_usb, "FILE_MANAGER_REFERENCE", altered_reference):
            try:
                stage_usb.hardware_preflight(NoUsb())
            except RuntimeError as exc:
                if "file_manager hardware screen reference differs" not in str(exc):
                    raise
            else:
                raise RuntimeError("altered hardware screen was accepted")
        stages = root / f".build/resident-distinct-postgc-candidate-{version}"
        bundle = root / f".build/resident-bundle-usb-{version}"
        stage_manifest, by_index, order = stage_usb.load_package(stages)
        bundle_manifest, _ = bundle_usb.check_package(bundle)
        if (len(order) != 41 or len(by_index) != 41 or
                len(bundle_manifest["records"]) != 5 or
                stage_manifest["target_name"] != "GCFIXD"):
            raise RuntimeError("extracted installer package differs")
    print(json.dumps({"release_sha256": verified["sha256"],
                      "files": verified["files"], "extracted_stage_count": 41,
                      "extracted_bundle_records": 5,
                      "reproducible_zip": True, "damaged_zip_rejected": True,
                      "altered_screen_rejected_before_usb": True,
                      "scope": "isolated offline extraction; no calculator"}, indent=2))


if __name__ == "__main__":
    main()
