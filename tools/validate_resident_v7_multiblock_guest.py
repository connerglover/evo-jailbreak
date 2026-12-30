"""Focused offline and disposable-guest controls for the disabled batch candidate."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace

from audit_launcher_registry import ROOT
from validate_resident_v7_controller import IDENTITY
from validate_resident_v7_desktop_guest import PERSISTENT
import run_resident_v7_multiblock_usb as multi
import run_resident_v7_usb as v7


POSITIVE = ROOT / ".build/v7-multiblock-guest-gd07-gd08"


def expect_failure(action, fragment: str) -> None:
    try:
        action()
    except RuntimeError as exc:
        if fragment not in str(exc):
            raise AssertionError(f"expected {fragment!r}; got {exc!r}") from exc
    else:
        raise AssertionError(f"expected refusal containing {fragment!r}")


class FakeRam:
    def __init__(self, names: list[str]):
        self.names = names
        self.deletions = 0

    def ram_python_names(self) -> list[str]:
        return self.names

    def cleanup(self, name: str) -> None:
        self.deletions += 1
        self.names = []


class AmbiguousGuest(multi.GuestDataDesktop):
    def stage_no_cleanup(self, index: int, program: Path):
        raise TimeoutError("uncertain disposable guest transfer")


def main(*, offline_only: bool = False) -> dict:
    metadata = v7.package()
    multi.reviewed_physical_gd06_parent(metadata)
    multi.reviewed_physical_gd07_parent(metadata)
    old = multi.PHYSICAL_GD06_FILE_SHA256
    multi.PHYSICAL_GD06_FILE_SHA256 = "0" * 64
    try:
        expect_failure(lambda: multi.reviewed_physical_gd06_parent(metadata),
                       "audited physical GD06 journal or intent differs")
    finally:
        multi.PHYSICAL_GD06_FILE_SHA256 = old
    old = multi.PHYSICAL_GD07_FILE_SHA256
    multi.PHYSICAL_GD07_FILE_SHA256 = "0" * 64
    try:
        expect_failure(lambda: multi.reviewed_physical_gd07_parent(metadata),
                       "audited physical GD07 journal or intent differs")
    finally:
        multi.PHYSICAL_GD07_FILE_SHA256 = old
    refused = subprocess.run([sys.executable,
        str(ROOT / "tools/run_resident_v7_multiblock_usb.py"), "--port", "UNCONNECTED"],
        cwd=ROOT, capture_output=True, text=True)
    if (refused.returncode == 0 or
            "physical multi-block writer is disabled before USB access" not in refused.stderr):
        raise RuntimeError("disabled multi-block CLI reached physical transport")
    output = Path(tempfile.mkdtemp(prefix="v7-multiblock-controls-", dir=ROOT / ".build"))
    disconnected = multi.DataDesktop("UNCONNECTED", output)
    disconnected.run_program = lambda *args: (_ for _ in ()).throw(
        AssertionError("physical transport reached"))
    expect_failure(lambda: disconnected.stage_no_cleanup(7,
        v7.PACKAGE / "stage-07-data.py"), "physical multi-block writer is disabled")
    fake_journal = v7.Journal(output / "cleanup.jsonl")
    fake_journal.bind(IDENTITY)
    wrong = FakeRam(["OTHER"])
    expect_failure(lambda: multi.checked_cleanup(wrong, "GDNEXT", fake_journal, 7),
                   "needs exactly GDNEXT")
    if wrong.deletions:
        raise RuntimeError("wrong-name RAM program was deleted")
    correct = FakeRam(["GDNEXT"])
    multi.checked_cleanup(correct, "GDNEXT", fake_journal, 7)
    if correct.deletions != 1 or correct.names:
        raise RuntimeError("exact-name RAM cleanup did not complete")

    positive = json.loads((POSITIVE / "summary.json").read_text())
    if ([row["stage"] for row in positive["blocks"]] != [7, 8] or
            [row["GDNEXT"] for row in positive["blocks"]] != [72, 73] or
            any(row["verified_exports"] != 13 for row in positive["blocks"])):
        raise RuntimeError("GD07/GD08 guest batch result differs")
    events = v7.Journal(POSITIVE / "batch.jsonl").events()
    if ([row["stage"] for row in events if row["event"] == "block_committed"] != [7, 8] or
            len([row for row in events if row["event"] == "cleanup_confirmed"]) != 8):
        raise RuntimeError("multi-block guest did not confirm all cleanup boundaries")
    for index in (7, 8):
        folder = POSITIVE / f"GD{index:02d}"
        stage_rows = v7.Journal(folder / f"GD{index:02d}.jsonl").events()
        if (stage_rows[-1]["event"] != "block_boundary_ok" or
                len([row for row in stage_rows if row["event"] == "block_writer_started"]) != 1 or
                [(row["phase"], row["count"]) for row in stage_rows
                 if row["event"] == "block_backup_checked"] !=
                [("write", 13), ("postflight", 13)] or
                not (folder / f"GD{index:02d}-writer-intent.json").is_file()):
            raise RuntimeError(f"GD{index:02d} lost writer intent or backup gate")
        parent_hash = (multi.GUEST_PARENT_HASH if index == 7 else
                       positive["blocks"][0]["journal_hash"])
        intent_runner = SimpleNamespace(index=index, parent_hash=parent_hash,
            stage=metadata["by_index"][index], identity=IDENTITY,
            intent=folder / f"GD{index:02d}-writer-intent.json")
        multi.checked_intent(intent_runner)
    tampered = output / "tampered-GD08-intent.json"
    tampered_data = json.loads((POSITIVE / "GD08/GD08-writer-intent.json").read_text())
    tampered_data["parent_hash"] = "0" * 64
    tampered.write_text(json.dumps(tampered_data) + "\n")
    intent_runner.intent = tampered
    expect_failure(lambda: multi.checked_intent(intent_runner),
                   "writer intent is missing or changed")

    if offline_only:
        summary = {"positive_GDNEXT": [72, 73], "verified_exports_each": 13,
                   "confirmed_cleanup_boundaries": 8,
                   "reviewed_physical_GD06_parent": True,
                   "reviewed_physical_GD07_parent": True,
                   "both_writer_intents_verified": True,
                   "tampered_intent_refused": True,
                   "physical_port_refused_before_usb": True,
                   "physical_usb_used": False, "evidence_dir": str(output)}
        (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        return summary

    ambiguous_dir = output / "ambiguous"
    expect_failure(lambda: multi.run_guest_batch(ambiguous_dir, 7,
                   guest_backend_type=AmbiguousGuest), "ambiguous; do not retry")
    journal = v7.Journal(ambiguous_dir / "GD07/GD07.jsonl")
    rows = journal.events()
    batch_rows = v7.Journal(ambiguous_dir / "batch.jsonl").events()
    if (not (ambiguous_dir / "GD07/GD07-writer-intent.json").is_file() or
            not any(row["event"] == "block_writer_ambiguous" for row in rows) or
            batch_rows[-1]["event"] != "block_halted" or
            not batch_rows[-1]["writer_intent_exists"] or
            (ambiguous_dir / "GD08").exists() or
            (ambiguous_dir / "GD07/working.flash").read_bytes()[PERSISTENT] !=
                multi.GUEST_SOURCE.read_bytes()[PERSISTENT]):
        raise RuntimeError("ambiguous first block did not stop the batch")
    summary = {"positive_GDNEXT": [72, 73], "verified_exports_each": 13,
               "confirmed_cleanup_boundaries": 8,
               "wrong_name_cleanup_refused": True,
               "physical_port_refused_before_usb": True,
               "physical_parent_tamper_refused": True,
               "ambiguous_writer_intent_retained": True,
               "tampered_intent_refused": True,
               "next_block_started_after_ambiguity": False,
               "physical_usb_used": False, "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline-only", action="store_true")
    args = parser.parse_args()
    print(json.dumps(main(offline_only=args.offline_only), indent=2))
