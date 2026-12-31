"""Offline gate for the portable v7 ZIP; all physical modes are disabled.

This adapter deliberately has no USB transport. It verifies the portable
package, saved 13-variable baseline, and a supplied fake/snapshot context.
Enabling a physical controller requires a separate review and entry point.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Mapping
import zipfile

from audit_launcher_registry import ROOT
from materialize_resident_v7 import verify_zip
from preflight_resident_v6_usb import BASELINE_INDEX, baseline, identity, parse_info
from usb_client import load_client


ZIP_SHA256 = "8fda3bd47f57cc9bf82b98e64d95af83a942cd9fea48f05e70473b5225333951"
PAYLOAD_INDEX = ROOT / "tools/v7_portable_payload_hashes.json"
PAYLOAD_INDEX_SHA256 = "da781aca723a8d72fa3eab25e578ef61035733acbd91803190c4efb5b78a9f4b"
SOURCE_FLASH_SHA256 = "1e176a068dbcacd6e1b1117587823f5301b70b671ae38123df328cdac7c6c7eb"
DEVICE_IDENTITY_SHA256 = "d36949b2d1cc503bf7a8eaaccd600ae26402c6b793cf28fef50f101e0e5e7d4c"
STAGE_PREFIX = ".build/resident-distinct-postgc-candidate-v7/"
WRAPPER_PREFIX = ".build/resident-bundle-usb-v7/"
ORDER = ("EVCKPA", "EVSB", "EVSC", "EVSD", "EVSA")
EXPECTED_GCRES = ("GCHOOK 42 14 16521492 4096 0x3b3f6da3",
                  "GCSPACE 16517352 1",
                  "GCAPPS 16531896 16530316 16526176")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def package(zip_path: Path, baseline_index: Path = BASELINE_INDEX) -> dict:
    verified = verify_zip(zip_path)
    if verified["sha256"] != ZIP_SHA256:
        raise RuntimeError("portable v7 whole-ZIP hash differs")
    raw = PAYLOAD_INDEX.read_bytes()
    if digest(raw) != PAYLOAD_INDEX_SHA256:
        raise RuntimeError("canonical v7 payload hash index differs")
    expected = json.loads(raw)
    if not isinstance(expected, dict) or len(expected) != 63:
        raise RuntimeError("canonical v7 payload inventory differs")
    with zipfile.ZipFile(zip_path) as archive:
        names = set(archive.namelist())
        if names != set(expected) | {"resident-v7-local-index.json"}:
            raise RuntimeError("portable v7 payload names differ")
        for name, sha in expected.items():
            if digest(archive.read(name)) != sha:
                raise RuntimeError(f"portable v7 payload differs: {name}")
        stages = json.loads(archive.read(STAGE_PREFIX + "manifest.json"))
        wrappers = json.loads(archive.read(WRAPPER_PREFIX + "manifest.json"))
        indices = [row["index"] for row in stages["stages"]]
        if (stages.get("source_flash_sha256") != SOURCE_FLASH_SHA256 or
                stages.get("source_record_fnv") != "0x3b3f6da3" or
                stages.get("target_name") != "GCFIXD" or
                stages.get("target_data_vma") != 16505064 or
                stages.get("target_header_vma") != 16517352 or
                len(indices) != 41 or indices != sorted(set(indices)) or
                indices[-3:] != [48, 49, 50] or
                wrappers.get("source_hook_data_sha256") != stages["target_data_sha256"] or
                tuple(wrappers.get("transfer_order", ())) != ORDER or
                [row["name"] for row in wrappers["records"]] != list(ORDER)):
            raise RuntimeError("portable v7 source layout or stage chain differs")
        for row in stages["stages"]:
            name = row["program"].replace("\\", "/")
            if not name.startswith(STAGE_PREFIX) or \
                    expected.get(name) != row["program_sha256"]:
                raise RuntimeError(f"portable v7 stage hash differs: {row['index']}")
        for row in wrappers["records"]:
            name = row["wrapper"].replace("\\", "/")
            if not name.startswith(WRAPPER_PREFIX) or \
                    expected.get(name) != row["wrapper_sha256"]:
                raise RuntimeError(f"portable v7 wrapper hash differs: {row['name']}")
    saved = baseline(baseline_index, load_client())
    if len(saved) != 13:
        raise RuntimeError("portable v7 saved Archive baseline differs")
    return {"zip_sha256": ZIP_SHA256, "payload_files": len(expected),
            "stages": len(indices), "wrappers": len(ORDER),
            "saved_archive_variables": len(saved),
            "source_flash_sha256": SOURCE_FLASH_SHA256,
            "expected_device_identity_sha256": DEVICE_IDENTITY_SHA256,
            "hardware_enabled": False,
            "scope": "offline package and saved-baseline verification"}


def verify_snapshot(info_text: str, gcres_lines: tuple[str, ...],
                    exports: Mapping[str, bytes],
                    baseline_index: Path = BASELINE_INDEX,
                    expected_identity: str = DEVICE_IDENTITY_SHA256) -> dict:
    parsed = parse_info(info_text)
    actual_identity = digest(json.dumps(identity(parsed), sort_keys=True).encode())
    if actual_identity != expected_identity:
        raise RuntimeError("portable v7 snapshot device identity differs")
    if tuple(gcres_lines) != EXPECTED_GCRES:
        raise RuntimeError("portable v7 snapshot Archive layout differs")
    saved = baseline(baseline_index, load_client())
    if set(exports) != set(saved):
        raise RuntimeError("portable v7 snapshot visible Archive names differ")
    for name, item in saved.items():
        data = exports[name]
        if len(data) != item["bytes"] or digest(data) != item["sha256"]:
            raise RuntimeError(f"portable v7 snapshot Archive backup differs: {name}")
    return {"device_identity_sha256": actual_identity,
            "gcres_lines": tuple(gcres_lines),
            "matched_archive_variables": len(saved),
            "scope": "supplied snapshot or fake transport, never live USB"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path)
    parser.add_argument("--baseline-index", type=Path, default=BASELINE_INDEX)
    parser.add_argument("--port")
    parser.add_argument("--probe", action="store_true")
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--transfer", action="store_true")
    args = parser.parse_args()
    if args.port or args.probe or args.install or args.transfer:
        parser.error("portable v7 physical USB modes are disabled")
    if not args.zip:
        parser.error("offline verification requires --zip")
    print(json.dumps(package(args.zip.resolve(), args.baseline_index.resolve()), indent=2))


if __name__ == "__main__":
    main()
