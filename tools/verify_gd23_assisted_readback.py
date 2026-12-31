"""Offline checks for a user-assisted GD23 target readback; no USB backend."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from audit_launcher_registry import ROOT
from preflight_resident_v6_usb import parse_directory
from plan_v7_gd19_dual_dispatch import BASELINE_NAMES, physical_baselines, read_bundle, sha
from resident_block_ocr import decode_block
from resident_status_ocr import decode as decode_status
from validate_v7_gd19_probe_evidence import source_contract
import reconcile_gd23_ambiguous_candidate as original
import run_gd23_reconciliation_physical_entry as prior
import run_resident_v7_usb as v7


FAILED_CLAIM_SHA = "23fce512e09bc80c3b15f1fd022c1e9f3dcad56f811821b811faa99b7a614323"
FAILED_LOCK_SHA = "e84429b7d9c69ed2e34978be0a4f0f293b107eeba95943015b2ecbaf82b8458f"
FAILED_EVENTS_SHA = "742398f56ebc708a97a028aae59e137f08877352eeb20a57790bef5935e4c96b"
FAILED = prior.PHYSICAL_OUTPUT
CLEAN_DIRECTORY = ROOT / ".build/usb-control/gd23-gdnext-ram-cleanup-2026-12-30-a/after-directory.txt"


def static_preflight() -> tuple[dict, dict[str, bytes]]:
    if original.inspect_saved_ambiguity()["state"] != "AWAITING_READBACK":
        raise RuntimeError("original GD23 writer ambiguity changed")
    prior.verify_physical_cleanup_receipt()
    for path, expected in ((FAILED / "claim.json", FAILED_CLAIM_SHA),
                           (prior.PHYSICAL_LOCK, FAILED_LOCK_SHA),
                           (FAILED / "evidence/events.jsonl", FAILED_EVENTS_SHA)):
        if not path.is_file() or sha(path.read_bytes()) != expected:
            raise RuntimeError("failed automatic readback evidence differs")
    events = [json.loads(line) for line in
              (FAILED / "evidence/events.jsonl").read_text(encoding="utf-8").splitlines()]
    if ([row.get("event") for row in events] !=
            ["v7_visible_backup_verified", "before_transfer"] or
            events[0].get("count") != 13 or events[1].get("sha256") !=
            original.original.GDNEXT_PROGRAM or
            (FAILED / "receipt.json").exists() or
            (original.PHYSICAL_STAGE / "boundary.json").exists()):
        raise RuntimeError("failed automatic readback was not pre-probe")
    manifest = read_bundle()
    contract = source_contract(23, manifest)
    baseline = physical_baselines(manifest)
    if (sha(v7.PACKAGE.joinpath("GDNEXT.py").read_bytes()) != contract["status_sha256"] or
            sha((ROOT / ".build/v7-next-block-probe-23-offline/GDBK23.py").read_bytes()) !=
            contract["block_probe_sha256"]):
        raise RuntimeError("read-only source-built probe files differ")
    return contract, baseline


def directory_action(directory: Path) -> dict:
    static_preflight()
    rows = parse_directory(directory.read_text(encoding="utf-8"))
    clean = parse_directory(CLEAN_DIRECTORY.read_text(encoding="utf-8"))
    if {(n, t, s) for n, t, s, loc in rows if loc == "ARC"} != \
            {(n, t, s) for n, t, s, loc in clean if loc == "ARC"}:
        raise RuntimeError("current visible Archive directory differs")
    python_ram = [row for row in rows if row[1] == 15 and row[3] == "RAM"]
    if not python_ram:
        return {"state": "READY_FOR_READONLY_PROBES", "python_ram": []}
    if python_ram == [prior.cleanup.ENTRY]:
        return {"state": "NEEDS_EXACT_GDNEXT_RAM_CLEANUP",
                "python_ram": ["GDNEXT type=15 RAM"]}
    raise RuntimeError("unexpected RAM Python script; stop for manual review")


def verify_exact_cleanup(before: Path, after: Path) -> dict:
    if directory_action(before)["state"] != "NEEDS_EXACT_GDNEXT_RAM_CLEANUP":
        raise RuntimeError("exact-name cleanup before-directory lacks GDNEXT")
    prior_rows = parse_directory(before.read_text(encoding="utf-8"))
    after_rows = parse_directory(after.read_text(encoding="utf-8"))
    if (after_rows != tuple(row for row in prior_rows if row != prior.cleanup.ENTRY) or
            directory_action(after)["state"] != "READY_FOR_READONLY_PROBES"):
        raise RuntimeError("RAM cleanup changed more than exact GDNEXT row")
    return {"state": "EXACT_GDNEXT_RAM_CLEANUP_VERIFIED",
            "before_sha256": sha(before.read_bytes()),
            "after_sha256": sha(after.read_bytes())}


def _exports(path: Path, baseline: dict[str, bytes]) -> dict[str, str]:
    if not path.is_dir() or {p.name for p in path.iterdir()} != \
            {f"{name}.bin" for name in BASELINE_NAMES}:
        raise RuntimeError("assisted readback needs exactly 13 named raw exports")
    hashes = {}
    for name in BASELINE_NAMES:
        raw = (path / f"{name}.bin").read_bytes()
        if raw != baseline[name]:
            raise RuntimeError(f"assisted readback {name} differs from physical backup")
        hashes[name] = sha(raw)
    return hashes


def verify_supplied_evidence(evidence: Path) -> dict:
    """Check supplied screens/files; do not turn them into a physical certificate."""
    contract, baseline = static_preflight()
    required = {"device-info-before.txt", "device-info-after.txt",
                "directory-before.txt", "directory-after.txt",
                "status.png", "block.png", "exports-before", "exports-after"}
    if not evidence.is_dir() or {p.name for p in evidence.iterdir()} != required:
        raise RuntimeError("assisted readback evidence set differs")
    before = evidence / "directory-before.txt"
    after = evidence / "directory-after.txt"
    if (directory_action(before)["state"] != "READY_FOR_READONLY_PROBES" or
            directory_action(after)["state"] != "READY_FOR_READONLY_PROBES" or
            v7.checked_identity((evidence / "device-info-before.txt").read_text(encoding="utf-8")) !=
            v7.checked_identity((evidence / "device-info-after.txt").read_text(encoding="utf-8"))):
        raise RuntimeError("assisted readback identity or Python RAM differs")
    first = _exports(evidence / "exports-before", baseline)
    second = _exports(evidence / "exports-after", baseline)
    if first != second:
        raise RuntimeError("assisted readback exports changed during probes")
    if decode_status(evidence / "status.png") != 88 or \
            decode_block(evidence / "block.png") != 44:
        raise RuntimeError("assisted readback is not GDNEXT88 and GDBLOCK44")
    return {"state": "USER_ASSISTED_EVIDENCE_MATCHES",
            "physical_completion": "REQUIRES_CAPTURE_CHRONOLOGY_REVIEW",
            "GDNEXT": 88, "GDBLOCK": 44, "archive_exports": 13,
            "status_program_sha256": contract["status_sha256"],
            "block_program_sha256": contract["block_probe_sha256"],
            "status_screen_sha256": sha((evidence / "status.png").read_bytes()),
            "block_screen_sha256": sha((evidence / "block.png").read_bytes()),
            "exports_sha256": first,
            "source_claim_sha256": FAILED_CLAIM_SHA,
            "scope": "supplied files only; no USB, writer, or automatic stage completion"}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--classify-directory", type=Path)
    group.add_argument("--verify-evidence", type=Path)
    group.add_argument("--verify-cleanup", nargs=2, type=Path)
    args = parser.parse_args(argv)
    if args.classify_directory:
        result = directory_action(args.classify_directory)
    elif args.verify_cleanup:
        result = verify_exact_cleanup(*args.verify_cleanup)
    elif args.verify_evidence:
        result = verify_supplied_evidence(args.verify_evidence)
    else:
        contract, _ = static_preflight()
        result = {"state": "AWAITING_USER_ASSISTED_READBACK",
                  "status_program_sha256": contract["status_sha256"],
                  "block_program_sha256": contract["block_probe_sha256"],
                  "physical_completion": "UNRESOLVED", "scope": "status only; no USB"}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
