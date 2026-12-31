"""Disabled, offline GD18 adapter for the portable v7 package.

This binds a portable release to the reviewed physical GD17 boundary and a
supplied, fresh GD18 read-only snapshot. It never opens USB or runs a writer.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import time
from typing import Mapping
import zipfile

from preflight_resident_v6_usb import BASELINE_INDEX, baseline, identity, parse_info
from run_v7_portable_usb import (DEVICE_IDENTITY_SHA256, STAGE_PREFIX,
                                 ZIP_SHA256, digest, package)
from usb_client import load_client
import run_gd11_recovery_candidate as original
import run_v7_after_gd12_offline as stage


STAGE = 18
PARENT_SHA256 = "5af47b8860b2613e9386404ccc94710044570750699c1c52a8c8ac3861916570"
STATUS = 82
BLOCK = 42


def verify_package(zip_path: Path, baseline_index: Path = BASELINE_INDEX) -> dict:
    """Bind the portable payload to the reviewed GD17 certificate and GD18 bytes."""
    portable = package(zip_path, baseline_index)
    parent = stage.reviewed_parent(STAGE)
    target = stage.artifacts(STAGE)
    if (parent["sha256"] != PARENT_SHA256 or parent["GDNEXT"] != STATUS or
            parent["device_identity_sha256"] != DEVICE_IDENTITY_SHA256):
        raise RuntimeError("GD17 reviewed parent differs")
    # package() checks every portable stage byte against the canonical map.
    # artifacts() independently checks the canonical GD18 stage and probe.
    if target["index"] != STAGE:
        raise RuntimeError("GD18 portable target differs")
    with zipfile.ZipFile(zip_path) as archive:
        if (digest(archive.read(STAGE_PREFIX + "stage-18-data.py")) !=
                target["writer_sha256"] or
                digest(archive.read(STAGE_PREFIX + "GDNEXT.py")) !=
                original.GDNEXT_PROGRAM):
            raise RuntimeError("GD18 portable stage or status probe differs")
    return {**portable, "parent_certificate_sha256": PARENT_SHA256,
            "stage": STAGE, "expected_GDNEXT": STATUS,
            "expected_GDBK18": BLOCK,
            "stage_writer_sha256": target["writer_sha256"],
            "block_probe_sha256": target["probe_sha256"],
            "physical_enabled": False}


def verify_snapshot(info_text: str, observations: tuple[object, object],
                    evidence: Path, exports: Mapping[str, bytes], *,
                    baseline_index: Path = BASELINE_INDEX,
                    now: float | None = None) -> dict:
    """Check supplied screen evidence, identity, and the saved 13 exports."""
    parent = stage.reviewed_parent(STAGE)
    target = stage.artifacts(STAGE)
    parsed = parse_info(info_text)
    actual_identity = digest(json.dumps(identity(parsed), sort_keys=True).encode())
    if actual_identity != parent["device_identity_sha256"]:
        raise RuntimeError("GD18 snapshot device identity differs")
    if len(observations) != 2:
        raise RuntimeError("GD18 snapshot needs both read-only probes")
    stamp = time.time() if now is None else now
    stage._fresh(observations[0], "GDNEXT", STATUS, original.GDNEXT_PROGRAM,
                 evidence, now=stamp)
    stage._fresh(observations[1], "GDBK18", BLOCK, target["probe_sha256"],
                 evidence, now=stamp, after=observations[0].captured_at)
    saved = baseline(baseline_index, load_client())
    if set(exports) != set(saved):
        raise RuntimeError("GD18 snapshot visible Archive names differ")
    for name, item in saved.items():
        data = exports[name]
        if len(data) != item["bytes"] or digest(data) != item["sha256"]:
            raise RuntimeError(f"GD18 snapshot Archive backup differs: {name}")
    return {"parent_certificate_sha256": PARENT_SHA256, "stage": STAGE,
            "device_identity_sha256": actual_identity,
            "preflight": [asdict(row) for row in observations],
            "matched_archive_variables": len(saved),
            "scope": "supplied offline evidence; no live USB"}


def claim_once(path: Path, verified: dict) -> None:
    """Record one offline review; never replay an existing or ambiguous claim."""
    if (verified.get("parent_certificate_sha256") != PARENT_SHA256 or
            verified.get("stage") != STAGE or
            verified.get("matched_archive_variables") != 13 or
            verified.get("zip_sha256") != ZIP_SHA256):
        raise RuntimeError("GD18 offline claim requires package and snapshot")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump({"kind": "portable_v7_gd18_offline_review_v1", **verified}, stream,
                  sort_keys=True, indent=2)
        stream.write("\n")


def review_once(zip_path: Path, info_text: str,
                observations: tuple[object, object], evidence: Path,
                exports: Mapping[str, bytes], receipt: Path, *,
                baseline_index: Path = BASELINE_INDEX,
                now: float | None = None) -> dict:
    """Verify both halves and create one offline receipt, with no transport."""
    if receipt.exists():
        raise RuntimeError("GD18 offline review receipt already exists; never replay")
    released = verify_package(zip_path, baseline_index)
    snapshot = verify_snapshot(info_text, observations, evidence, exports,
                               baseline_index=baseline_index, now=now)
    combined = {**released, **snapshot}
    claim_once(receipt, combined)
    return combined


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
        parser.error("portable GD18 physical USB modes are disabled")
    if not args.zip:
        parser.error("offline verification requires --zip")
    print(json.dumps(verify_package(args.zip.resolve(),
                                    args.baseline_index.resolve()), indent=2))


if __name__ == "__main__":
    main()
