"""Resume and corruption controls for the disposable GD18–GD20 guest batch."""

from __future__ import annotations

import json
from pathlib import Path

from audit_launcher_registry import ROOT
import run_gd11_recovery_physical_candidate as recovery
import run_v7_dynamic_guest_batch as batch


TRIAL = ROOT / ".build/v7-dynamic-guest-batch-trial-c"
EXPECTED_BOUNDARIES = (
    "3ba6490171046337c758b47147c38c9dd415b0b52fe6586525a17c4e7e207180",
    "f15dd1421a19da444f0dd97933e807dcfa784e99560b261db36180b04be6a120",
    "a0abe2f846832e2f3c4913517bd34240a477deca27c068d6bb299447dd46ae87",
)
EXPECTED_FLASHES = (
    "9f9856769e9c3290e2da76b6875f5e2ef3981dab5db720fcb884a6a6cd9e8bd0",
    "a747170ef129658460112e38db482d56e8a38f56688d3158a70d3de70f266c1f",
    "b2806432dd1fe1b4d53dc6e565b5573f67b3087b462f3bd145b66c968466e776",
)


def expect_refusal(label: str, mutate: Path, replacement: bytes) -> None:
    original = mutate.read_bytes()
    try:
        mutate.write_bytes(replacement)
        try:
            batch.run_batch(TRIAL, 20)
        except (RuntimeError, ValueError, OSError):
            pass
        else:
            raise RuntimeError(f"{label} corruption did not stop resume")
    finally:
        mutate.write_bytes(original)


def main() -> dict:
    if batch.PHYSICAL_BATCH_ENABLED:
        raise RuntimeError("physical batch mode unexpectedly enabled")
    initial = batch.run_batch(TRIAL, 20)
    boundaries = [TRIAL / f"GD{stage:02d}/boundary.json" for stage in (18, 19, 20)]
    intents = [TRIAL / f"GD{stage:02d}-batch-claim.json" for stage in (18, 19, 20)]
    flashes = [TRIAL / f"GD{stage:02d}/evidence/working.flash" for stage in (18, 19, 20)]
    if (tuple(batch.digest(path) for path in boundaries) != EXPECTED_BOUNDARIES or
            tuple(batch.digest(path) for path in flashes) != EXPECTED_FLASHES):
        raise RuntimeError("pinned three-stage guest evidence differs")
    before = [(batch.digest(path), path.stat().st_mtime_ns) for path in
              [*boundaries, *intents, *flashes]]
    resumed = batch.run_batch(TRIAL, 20)
    after = [(batch.digest(path), path.stat().st_mtime_ns) for path in
             [*boundaries, *intents, *flashes]]
    if initial != resumed or before != after or len(initial["completed"]) != 3:
        raise RuntimeError("completed batch restarted a writer")

    first = json.loads(boundaries[0].read_text(encoding="utf-8"))
    screen = Path(first["preflight"][0]["screen"])
    screen_raw = screen.read_bytes()
    expect_refusal("screenshot", screen, screen_raw[:-1] + bytes([screen_raw[-1] ^ 1]))
    event_log = TRIAL / "GD18/evidence/events.jsonl"
    lines = event_log.read_bytes().splitlines(keepends=True)
    if len(lines) < 2:
        raise RuntimeError("missing guest event sequence")
    expect_refusal("event order", event_log, b"".join([lines[1], lines[0], *lines[2:]]))
    exported = TRIAL / "GD19/evidence/archive-exports-3/00.cbor"
    export_raw = exported.read_bytes()
    expect_refusal("USB export", exported, export_raw[:-1] + bytes([export_raw[-1] ^ 1]))
    restored = batch.run_batch(TRIAL, 20)
    if restored != initial:
        raise RuntimeError("restored batch no longer resumes read-only")

    # A durable intent without its stage output is ambiguous even when the
    # preceding three boundaries are complete. Leave it as a test artifact.
    partial = TRIAL / "GD21-batch-claim.json"
    if partial.exists():
        raise RuntimeError("GD21 partial-control intent already exists")
    recovery.create_once(partial, {"kind": "intent-only-negative-control"})
    try:
        batch.run_batch(TRIAL, 21)
    except RuntimeError as exc:
        if "partial batch claim" not in str(exc):
            raise RuntimeError("partial intent refused for the wrong reason") from exc
    else:
        raise RuntimeError("partial GD21 intent was replayed")
    return {"scope": "GD18–GD20 disposable guest only; no COM4",
            "boundary_sha256": [batch.digest(path) for path in boundaries],
            "restart_without_replay": True,
            "corrupted_screen_event_export_refused": True,
            "partial_GD21_intent_refused": True,
            "physical_batch_enabled": False,
            "root": str(TRIAL)}


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
