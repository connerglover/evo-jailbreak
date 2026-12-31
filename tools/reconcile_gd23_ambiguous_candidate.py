"""Offline GD23 ambiguity inspection and disabled read-only guest reconciliation.

This module has no physical transport and no writer. A physical follow-up
requires a separately reviewed read-only adapter and fresh live evidence.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from audit_launcher_registry import ROOT
from plan_v7_gd19_dual_dispatch import (BASELINE_NAMES, GD19_PATH,
                                        read_bundle, sha)
from validate_v7_gd19_probe_evidence import source_contract
import run_gd11_recovery_candidate as original
import run_gd23_postreadback_candidate as guest
import run_v7_after_gd12_offline as offline


STAGE = 23
PHYSICAL_RECONCILIATION_ENABLED = False
PHYSICAL_STAGE = GD19_PATH.parent / "GD23"
PHYSICAL_LOCK = original.BASE / "GD23-after-GD22-one-use-entry-lock.json"
CLAIM_SHA = "bf76db4bb20785b5176c647e90029cb6bc9ea1c607a1dd5d645bac3036c0bcca"
MARKER_SHA = "34b30e4278fb3453ecaa447a7bfc2f0848f52a13e578c7abf8a6294b91626ca1"
LOCK_SHA = "7098ef6f0b7377a92ba6f3a6a38670c00ca16394f98056e28630ab4fff1dc801"
EVENTS_SHA = "e3923cbfc619f96a7d8c44bcb9ab0d307b4f1dda f0ba6057281d7184f9df64f5".replace(" ", "")
WRITER_SCREEN_SHA = "49966814effc8e5c40043f11bd593b3bfc6bd68c3b5ee6169ecfad84a7420284"
PHYSICAL_GD22_SHA = guest.PHYSICAL_GD22_SHA
GUEST_SOURCE = ROOT / ".build/v7-gd23-after-gd22-mi6ichnr/success/evidence/working.flash"


def _pin(path: Path, expected: str, label: str) -> None:
    if not path.is_file() or sha(path.read_bytes()) != expected:
        raise RuntimeError(f"saved GD23 {label} is missing or differs")


def inspect_saved_ambiguity() -> dict:
    """Return AWAITING_READBACK only for the exact saved interrupted attempt."""
    if PHYSICAL_RECONCILIATION_ENABLED or (PHYSICAL_STAGE / "boundary.json").exists():
        raise RuntimeError("GD23 reconciliation expects an unresolved physical stage")
    evidence = PHYSICAL_STAGE / "evidence"
    claim_path = PHYSICAL_STAGE / "claim.json"
    marker_path = evidence / "stage-marker.json"
    events_path = evidence / "events.jsonl"
    for path, pin, label in ((claim_path, CLAIM_SHA, "claim"),
                             (marker_path, MARKER_SHA, "marker"),
                             (PHYSICAL_LOCK, LOCK_SHA, "one-use lock"),
                             (events_path, EVENTS_SHA, "event log")):
        _pin(path, pin, label)
    manifest = read_bundle()
    contract = source_contract(STAGE, manifest)
    claim = json.loads(claim_path.read_text(encoding="utf-8"))
    marker = json.loads(marker_path.read_text(encoding="utf-8"))
    lock = json.loads(PHYSICAL_LOCK.read_text(encoding="utf-8"))
    if (claim != {**marker, "evidence_marker_sha256": MARKER_SHA} or
            claim.get("stage") != STAGE or claim.get("archive_exports") != 13 or
            claim.get("parent_certificate_sha256") != PHYSICAL_GD22_SHA or
            claim.get("probe_sha256") != contract["block_probe_sha256"] or
            claim.get("writer_sha256") != contract["writer_sha256"] or
            lock.get("stage") != STAGE or lock.get("parent_sha256") != PHYSICAL_GD22_SHA or
            offline.REVIEWED_PARENT_SHA256.get(STAGE) != PHYSICAL_GD22_SHA or
            offline.reviewed_parent(STAGE)["sha256"] != PHYSICAL_GD22_SHA):
        raise RuntimeError("saved GD23 claim, parent, or source package differs")
    probes = claim.get("preflight")
    if not isinstance(probes, list) or len(probes) != 2:
        raise RuntimeError("saved GD23 prewrite probes missing")
    first = offline._historical_observation(probes[0], "GDNEXT", 87,
                                             contract["status_sha256"], evidence)
    offline._historical_observation(probes[1], "GDBK23", 42,
                                     contract["block_probe_sha256"], evidence, after=first)
    events = [json.loads(line) for line in events_path.read_text(encoding="utf-8").splitlines()]
    expected = ["v7_visible_backup_verified", "before_transfer", "before_run",
                "result_captured", "before_transfer", "before_run", "result_captured",
                "v7_visible_backup_verified", "before_transfer", "before_run",
                "result_captured", "before_transfer", "before_run"]
    if ([row.get("event") for row in events] != expected or
            [events[i].get("sha256") for i in (1, 4, 8, 11)] !=
            [contract["status_sha256"], contract["block_probe_sha256"],
             contract["writer_sha256"], contract["status_sha256"]] or
            [events[i].get("sha256") for i in (3, 6)] !=
            [probes[0]["screen_sha256"], probes[1]["screen_sha256"]] or
            events[10].get("sha256") != WRITER_SCREEN_SHA or
            events[10].get("screenshot") != str(
                evidence / "v7-after-gd12-gd23-c441a8b1b0894b5b9201568e1ac0ac28-result.png") or
            events[11].get("label") != events[12].get("label")):
        raise RuntimeError("saved GD23 event chronology differs")
    writer_screen = Path(events[10]["screenshot"])
    _pin(writer_screen, WRITER_SCREEN_SHA, "writer screenshot")
    if offline.native_result(writer_screen) != 42:
        raise RuntimeError("saved GD23 writer screenshot is not NATIVE 42")
    baseline = manifest["input"]["physical_backup_exports"]
    if set(baseline) != set(BASELINE_NAMES):
        raise RuntimeError("saved input lacks exactly 13 user Archive exports")
    for name in BASELINE_NAMES:
        copies = sorted(evidence.glob(f"baseline-{name}-*.bin"))
        if len(copies) != 2 or any(
                len(p.read_bytes()) != baseline[name]["bytes"] or
                sha(p.read_bytes()) != baseline[name]["sha256"] for p in copies):
            raise RuntimeError(f"saved GD23 prewrite {name} exports differ")
    return {"state": "AWAITING_READBACK", "stage": 23, "pre_GDNEXT": 87,
            "pre_GDBK23": 42, "writer_screen": "NATIVE 42",
            "postflight_result": "MISSING", "user_exports_before_writer": 13,
            "saved_claim_sha256": CLAIM_SHA, "saved_events_sha256": EVENTS_SHA,
            "physical_GD22_parent_sha256": PHYSICAL_GD22_SHA,
            "required_fresh_read_only": ["identity and empty Python RAM",
                                         "13 user Archive exports match pinned baseline",
                                         "GDNEXT 88", "GDBK23 44",
                                         "13 user Archive exports unchanged after probes"],
            "physical_reconciliation_enabled": False}


def run_guest_readback(output: Path, *, fault: str | None = None) -> dict:
    state = inspect_saved_ambiguity()
    result = guest.run_guest_once(GUEST_SOURCE, output, fault=fault)
    if result["GDNEXT"] != 88 or result["GDBK23"] != 44 or result["archive_exports"] != 13:
        raise RuntimeError("GD23 guest readback result differs")
    return {"saved_physical_state": state["state"],
            "guest_readback": result, "physical_result": "UNRESOLVED"}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    print(json.dumps(inspect_saved_ambiguity(), indent=2))


if __name__ == "__main__":
    main()
