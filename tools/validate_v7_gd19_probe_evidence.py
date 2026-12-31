"""Offline, read-only source-derived evidence checks for D data stages.

This module never opens a USB port. The existing physical boundary proves
fresh prewrite GDNEXT/GDBK and postwrite GDNEXT screenshots. A separate
postwrite GDBK=44 receipt is required for explicit block readback proof.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import tempfile
import time

from audit_launcher_registry import ROOT
from build_resident_v7_block_probe import build as build_probe
from plan_v7_gd19_dual_dispatch import (GD19_PATH, PACKAGE_PATH,
                                        physical_baselines, read_bundle, sha)
from validate_gd12_recovery_parent import checked_transport_events
import run_gd11_recovery_candidate as original
import run_v7_after_gd12_offline as offline
import run_resident_v7_usb as v7


DATA_STAGES = (*range(20, 27), *range(32, 43))


def source_contract(index: int, manifest: dict) -> dict:
    if index not in DATA_STAGES:
        raise RuntimeError("no reviewed D data probe contract for this stage")
    item = next((s for s in manifest["stages"] if s["id"] == f"d:{index:02d}"), None)
    if item is None or item["label"] != "data" or item["bytes"] != 256:
        raise RuntimeError("bundle D data stage differs")
    with tempfile.TemporaryDirectory(prefix=f"gd{index:02d}-evidence-probe-",
                                     dir=ROOT / ".build") as temporary:
        generated = build_probe(index, Path(temporary) / "probe")
    packaged = v7.package()["by_index"].get(index)
    if (packaged is None or packaged.get("content_sha256") != item["content_sha256"] or
            packaged.get("target_vma") != item["target_vma"] or
            packaged.get("program_sha256") != item["program_sha256"]):
        raise RuntimeError("v7 source package lacks D data block")
    writer = v7.PACKAGE / f"stage-{index:02d}-data.py"
    if not writer.is_file() or offline.digest(writer) != item["program_sha256"]:
        raise RuntimeError("frozen source-derived D writer differs")
    if offline.probe_path(index).is_file():
        saved = offline.artifacts(index)
        if saved["probe_sha256"] != generated["program_sha256"]:
            raise RuntimeError("saved source-derived probe differs from rebuild")
    built = {"index": index, "probe_sha256": generated["program_sha256"],
             "writer_sha256": offline.digest(writer),
             "target_sha256": generated["target_sha256"],
             "target_vma": generated["target_vma"],
             "status_sha256": original.GDNEXT_PROGRAM}
    if (built["writer_sha256"] != item["program_sha256"] or
            built["target_sha256"] != item["content_sha256"] or
            built["target_vma"] != item["target_vma"] or
            built["status_sha256"] != original.GDNEXT_PROGRAM):
        raise RuntimeError("source-built writer, probe, or target differs from bundle")
    return {"stage": index, "status_sha256": built["status_sha256"],
            "block_probe_sha256": built["probe_sha256"],
            "writer_sha256": built["writer_sha256"],
            "target_sha256": built["target_sha256"],
            "target_vma": built["target_vma"]}


def boundary_receipt(index: int, boundary: Path, contract: dict,
                     baseline: dict[str, bytes]) -> dict:
    evidence = boundary.parent / "evidence"
    if not boundary.is_file() or not evidence.is_dir():
        raise RuntimeError("saved stage boundary/evidence is missing")
    cert = json.loads(boundary.read_text())
    claim = boundary.parent / "claim.json"
    marker = evidence / "stage-marker.json"
    if (not claim.is_file() or not marker.is_file() or
            cert.get("stage") != index or cert.get("GDNEXT") != index + 65 or
            cert.get("claim_sha256") != offline.digest(claim) or
            cert.get("evidence_marker_sha256") != offline.digest(marker) or
            cert.get("writer_sha256") != contract["writer_sha256"] or
            cert.get("probe_sha256") != contract["block_probe_sha256"] or
            cert.get("archive_exports") != 13):
        raise RuntimeError("stage certificate, marker, or source pins differ")
    probes = cert.get("preflight")
    if not isinstance(probes, list) or len(probes) != 2:
        raise RuntimeError("stage preflight observations missing")
    first = offline._historical_observation(probes[0], "GDNEXT", index + 64,
                                             contract["status_sha256"], evidence)
    second = offline._historical_observation(probes[1], f"GDBK{index:02d}", 42,
                                              contract["block_probe_sha256"],
                                              evidence, after=first)
    started = cert.get("writer_started_at")
    if (type(started) not in (float, int) or
            not 0 <= started - first <= offline.MAX_PROBE_AGE or
            not 0 <= started - second <= offline.MAX_PROBE_AGE):
        raise RuntimeError("prewrite source-derived probe was stale")
    writer_at = offline._historical_observation(cert.get("writer_result", {}),
                                                 f"GD{index:02d}", 42,
                                                 contract["writer_sha256"],
                                                 evidence, after=started)
    post_at = offline._historical_observation(cert.get("postflight", {}),
                                               "GDNEXT", index + 65,
                                               contract["status_sha256"],
                                               evidence, after=writer_at)
    checked_transport_events(evidence / "events.jsonl",
                             [*probes, cert["writer_result"], cert["postflight"]])
    observed = physical_baselines(read_bundle(), evidence)
    if observed != baseline:
        raise RuntimeError("stage's 39 Archive exports differ from saved physical baseline")
    return {"stage": index, "certificate_sha256": offline.digest(boundary),
            "pre_status": index + 64, "pre_block": 42,
            "writer_result": 42, "post_status": index + 65,
            "post_status_at": post_at, "source_contract": contract,
            "archive_export_names": len(observed),
            "event_log_sha256": offline.digest(evidence / "events.jsonl"),
            "scope": "saved screenshots/events/exports; no new device read"}


def independent_physical_pin(index: int, certificate: Path) -> str:
    """Require the separately pinned and recursively reviewed physical chain."""
    pinned = offline.REVIEWED_PARENT_SHA256.get(index + 1)
    if pinned is None or offline.digest(certificate) != pinned:
        raise RuntimeError("physical certificate lacks an independent reviewed pin")
    checked = offline.reviewed_parent(index + 1)
    if checked["sha256"] != pinned:
        raise RuntimeError("reviewed physical predecessor chain differs")
    return pinned


def postreadback_receipt(index: int, receipt_path: Path, contract: dict,
                         *, boundary_sha256: str, after: float,
                         now: float | None = None) -> dict:
    """Validate separate GDBK=44 capture; receipt is not a write command."""
    receipt = json.loads(receipt_path.read_text())
    evidence = receipt_path.parent
    if (receipt.get("stage") != index or
            receipt.get("boundary_sha256") != boundary_sha256):
        raise RuntimeError("postreadback stage or boundary binding missing")
    status = receipt.get("status_observation")
    status_at = (offline._historical_observation(status, "GDNEXT", index + 65,
                                                 contract["status_sha256"], evidence,
                                                 after=after)
                 if status is not None else after)
    observed = receipt.get("observation", {})
    captured_at = offline._historical_observation(observed, f"GDBK{index:02d}", 44,
                                                   contract["block_probe_sha256"],
                                                   evidence, after=status_at)
    checked_transport_events(evidence / "events.jsonl",
                             ([status, observed] if status is not None else [observed]))
    current = time.time() if now is None else now
    if not 0 <= current - captured_at <= offline.MAX_PROBE_AGE:
        raise RuntimeError("postwrite block readback was stale")
    return {"stage": index, "readback": 44,
            "probe_sha256": contract["block_probe_sha256"],
            "receipt_sha256": offline.digest(receipt_path),
            "screen_sha256": observed["screen_sha256"],
            "event_log_sha256": offline.digest(evidence / "events.jsonl")}


def main(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=int)
    parser.add_argument("--postreadback", type=Path)
    args = parser.parse_args(argv)
    manifest = read_bundle(PACKAGE_PATH)
    baseline = physical_baselines(manifest)
    contract = source_contract(args.stage, manifest)
    boundary = GD19_PATH.parent / f"GD{args.stage:02d}/boundary.json"
    checked = boundary_receipt(args.stage, boundary, contract, baseline)
    checked["independent_physical_pin"] = independent_physical_pin(args.stage, boundary)
    if args.postreadback:
        readback = postreadback_receipt(args.stage, args.postreadback, contract,
                                        boundary_sha256=checked["certificate_sha256"],
                                        after=checked["post_status_at"])
        checked["postreadback"] = readback
    else:
        checked["postreadback"] = "MISSING; source-derived GDBK=44 not captured"
    print(json.dumps(checked, indent=2))
    return checked


if __name__ == "__main__":
    main()
