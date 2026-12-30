"""Focused fake and disposable-guest controls for disabled physical grouping."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace

from audit_launcher_registry import ROOT
from validate_resident_v7_controller import IDENTITY
import run_resident_v7_grouped_physical_candidate as candidate
import run_resident_v7_multiblock_usb as multi
import run_resident_v7_usb as v7


POSITIVE = ROOT / ".build/v7-grouped-physical-candidate-gd08-gd09"
POSITIVE_CURRENT = ROOT / ".build/v7-grouped-physical-candidate-gd09-gd10"
POSITIVE_NEXT = ROOT / ".build/v7-grouped-physical-candidate-gd10"


def expect_failure(action, fragment: str) -> None:
    try:
        action()
    except RuntimeError as exc:
        if fragment not in str(exc):
            raise AssertionError(f"expected {fragment!r}, got {exc!r}") from exc
    else:
        raise AssertionError(f"expected refusal: {fragment}")


class FakeDirectory:
    def __init__(self, name="GDNEXT", *, extra=False, drift=False):
        self.name = name
        self.extra = extra
        self.drift = drift
        self.deletions = 0

    def call(self, *args):
        if args != ("--list-files",):
            raise AssertionError("unexpected fake USB call")
        rows = ["  Image1 type=5 size=100 ARC"]
        if self.deletions and self.drift:
            rows[0] = "  Image1 type=5 size=101 ARC"
        if self.name:
            rows.append(f"  {self.name} type=15 size=100 RAM")
        if self.extra:
            rows.append("  OTHER type=15 size=100 RAM")
        return "\n".join(rows) + "\n"

    def ram_python_names(self):
        return [self.name] if self.name else []

    def cleanup(self, name):
        self.deletions += 1
        if name != self.name:
            raise AssertionError("wrong fake cleanup name")
        self.name = None


class AmbiguousGuest(candidate.GuestDataDesktop):
    def stage_no_cleanup(self, index, program):
        raise TimeoutError("uncertain guest writer")


def main(*, offline_only=False) -> dict:
    metadata = v7.package()
    candidate.reviewed_physical_gd10_parent(metadata)
    old_hash = candidate.PHYSICAL_GD10_FILE_SHA256
    candidate.PHYSICAL_GD10_FILE_SHA256 = "0" * 64
    try:
        expect_failure(lambda: candidate.reviewed_physical_gd10_parent(metadata),
                       "audited physical GD10 journal or intent differs")
    finally:
        candidate.PHYSICAL_GD10_FILE_SHA256 = old_hash
    result = subprocess.run([sys.executable,
        str(ROOT / "tools/run_resident_v7_grouped_physical_candidate.py"),
        "--port", "COM4"], cwd=ROOT, capture_output=True, text=True)
    if (result.returncode == 0 or
            "physical grouped USB is disabled before transport creation" not in result.stderr):
        raise RuntimeError("grouped CLI accepted a physical port")
    explicit = subprocess.run([sys.executable,
        str(ROOT / "tools/run_resident_v7_grouped_physical_candidate.py"),
        "--physical-batch", "--port", "COM4", "--journal-dir",
        str(ROOT / ".build/usb-control/must-not-exist-grouped")],
        cwd=ROOT, capture_output=True, text=True)
    if (explicit.returncode == 0 or
            "physical grouped USB is disabled before transport creation" not in explicit.stderr or
            (ROOT / ".build/usb-control/must-not-exist-grouped").exists()):
        raise RuntimeError("explicit grouped CLI reached physical transport")
    output = Path(tempfile.mkdtemp(prefix="v7-grouped-physical-controls-", dir=ROOT / ".build"))
    fake_log = v7.Journal(output / "fake.jsonl")
    fake_log.bind(IDENTITY)
    before = (("Image1", 5, 100, "ARC"),)
    wrong = FakeDirectory("WRONG")
    expect_failure(lambda: candidate.exact_directory_cleanup(
        wrong, "GDNEXT", before, fake_log, 8, "preflight"), "changed more")
    if wrong.deletions:
        raise RuntimeError("wrong-name cleanup deleted RAM")
    extra = FakeDirectory(extra=True)
    expect_failure(lambda: candidate.exact_directory_cleanup(
        extra, "GDNEXT", before, fake_log, 8, "preflight"), "changed more")
    if extra.deletions:
        raise RuntimeError("extra RAM entry was deleted")
    drift = FakeDirectory(drift=True)
    expect_failure(lambda: candidate.exact_directory_cleanup(
        drift, "GDNEXT", before, fake_log, 8, "preflight"), "restore the full directory")
    if drift.deletions != 1:
        raise RuntimeError("postcleanup directory drift was not exercised")
    expect_failure(lambda: candidate.run_physical_candidate(
        "COM4", output / "must-not-exist"), "disabled before USB")
    if (output / "must-not-exist").exists():
        raise RuntimeError("disabled physical candidate created a journal")
    marker = output / "fake-parent-claim.json"
    claim_sha256 = candidate.claim_parent_once(marker, output / "claimed-batch", [9, 10])
    if candidate.digest(marker.read_bytes()) != claim_sha256:
        raise RuntimeError("durable parent claim was not written exactly")
    expect_failure(lambda: candidate.claim_parent_once(
        marker, output / "claimed-batch-after-deletion", [9, 10]),
        "parent claim exists")

    positive = json.loads((POSITIVE / "summary.json").read_text())
    if ([row["stage"] for row in positive["blocks"]] != [8, 9] or
            [row["GDNEXT"] for row in positive["blocks"]] != [73, 74] or
            any(row["exports"] != 13 for row in positive["blocks"])):
        raise RuntimeError("grouped GD08/GD09 guest result differs")
    batch = v7.Journal(POSITIVE / "grouped.jsonl").events()
    if (len([r for r in batch if r["event"] == "exact_cleanup_done"]) != 8 or
            [r["stage"] for r in batch if r["event"] == "block_complete"] != [8, 9] or
            batch[-1]["event"] != "batch_complete"):
        raise RuntimeError("grouped guest missed cleanup or a block boundary")
    for index in (8, 9):
        folder = POSITIVE / f"GD{index:02d}"
        rows = v7.Journal(folder / f"GD{index:02d}.jsonl").events()
        if (rows[-1]["event"] != "block_boundary_ok" or
                [(r["phase"], r["count"]) for r in rows
                 if r["event"] == "block_backup_checked"] !=
                [("write", 13), ("postflight", 13)] or
                not (folder / f"GD{index:02d}-writer-intent.json").is_file()):
            raise RuntimeError(f"GD{index:02d} lost its backup or one-use intent")
    expect_failure(lambda: candidate.run_guest(POSITIVE), "new directory")

    current = json.loads((POSITIVE_CURRENT / "summary.json").read_text())
    if ([row["stage"] for row in current["blocks"]] != [9, 10] or
            [row["GDNEXT"] for row in current["blocks"]] != [74, 75] or
            current["physical_parent_hash"] != candidate.PHYSICAL_GD08_HASH or
            any(row["exports"] != 13 for row in current["blocks"])):
        raise RuntimeError("current GD09/GD10 guest result differs")
    current_batch = v7.Journal(POSITIVE_CURRENT / "grouped.jsonl").events()
    if (len([r for r in current_batch if r["event"] == "exact_cleanup_done"]) != 8 or
            [r["stage"] for r in current_batch if r["event"] == "block_complete"] != [9, 10] or
            current_batch[-1]["event"] != "batch_complete"):
        raise RuntimeError("current guest missed directory cleanup or a boundary")
    first_done = next(r["seq"] for r in current_batch
                      if r["event"] == "block_complete" and r["stage"] == 9)
    next_started = next(r["seq"] for r in current_batch
                        if r["event"] == "block_started" and r["stage"] == 10)
    if first_done >= next_started:
        raise RuntimeError("second block started before the first boundary completed")
    for index in (9, 10):
        folder = POSITIVE_CURRENT / f"GD{index:02d}"
        rows = v7.Journal(folder / f"GD{index:02d}.jsonl").events()
        if (rows[-1]["event"] != "block_boundary_ok" or
                [(r["phase"], r["count"]) for r in rows
                 if r["event"] == "block_backup_checked"] !=
                [("write", 13), ("postflight", 13)] or
                not (folder / f"GD{index:02d}-writer-intent.json").is_file()):
            raise RuntimeError(f"GD{index:02d} lost backup or one-use intent")
    altered = json.loads((POSITIVE_CURRENT / "GD09/GD09-writer-intent.json").read_text())
    altered["parent_hash"] = "0" * 64
    altered_path = output / "altered-GD09-intent.json"
    altered_path.write_text(json.dumps(altered) + "\n")
    prior_runner = SimpleNamespace(index=9,
        parent_hash=candidate.GUEST_PARENT_09_HASH,
        stage=metadata["by_index"][9], identity=IDENTITY, intent=altered_path)
    expect_failure(lambda: multi.checked_intent(prior_runner),
                   "writer intent is missing or changed")
    latest = json.loads((POSITIVE_NEXT / "summary.json").read_text())
    if ([row["stage"] for row in latest["blocks"]] != [10] or
            [row["GDNEXT"] for row in latest["blocks"]] != [75] or
            latest["physical_parent_hash"] != candidate.PHYSICAL_GD09_HASH or
            latest["blocks"][0]["exports"] != 13):
        raise RuntimeError("current GD10 guest result differs")
    latest_rows = v7.Journal(POSITIVE_NEXT / "grouped.jsonl").events()
    if (len([r for r in latest_rows if r["event"] == "exact_cleanup_done"]) != 4 or
            latest_rows[-1]["event"] != "batch_complete" or
            not (POSITIVE_NEXT / "GD10/GD10-writer-intent.json").is_file()):
        raise RuntimeError("current GD10 missed cleanup or intent")

    summary = {"historical_two_block_GDNEXT": [74, 75],
               "current_GDNEXT": 75, "exports_each": 13,
               "full_directory_cleanup_boundaries": 8,
               "wrong_name_refused_before_delete": True,
               "extra_entry_refused_before_delete": True,
               "postdelete_directory_drift_refused": True,
               "physical_port_refused_before_usb": True,
               "physical_GD10_parent_tamper_refused": True,
               "deleted_batch_cannot_reclaim_parent": True,
               "one_use_intent_each": True, "batch_replay_refused": True,
               "prior_intent_tamper_refused": True,
               "physical_usb_used": False, "evidence_dir": str(output)}
    if not offline_only:
        ambiguous = output / "ambiguous"
        expect_failure(lambda: candidate.run_guest(ambiguous, 10, first=10,
                       backend_type=AmbiguousGuest), "ambiguous; do not retry")
        stage = v7.Journal(ambiguous / "GD10/GD10.jsonl").events()
        events = v7.Journal(ambiguous / "grouped.jsonl").events()
        if (not (ambiguous / "GD10/GD10-writer-intent.json").is_file() or
                not any(r["event"] == "block_writer_ambiguous" for r in stage) or
                events[-1]["event"] != "block_halted" or
                (ambiguous / "GD11").exists()):
            raise RuntimeError("ambiguous GD10 did not halt before GD11")
        expect_failure(lambda: candidate.run_guest(ambiguous, 10, first=10), "new directory")
        summary["ambiguous_writer_halted_and_not_replayed"] = True
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline-only", action="store_true")
    args = parser.parse_args()
    print(json.dumps(main(offline_only=args.offline_only), indent=2))
