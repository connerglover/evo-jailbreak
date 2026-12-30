"""Read-only GD07-bound GDNEXT72 and exact-name RAM cleanup trial.

This has no stage writer or grouped installer path. A failure leaves the
one-use journal for review and never retries a transfer or deletion.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from audit_launcher_registry import ROOT
from preflight_resident_v6_usb import parse_directory
from resident_status_ocr import decode as decode_status
import run_resident_v7_multiblock_usb as multi
import run_resident_v7_usb as v7


def trial(backend_factory, journal_dir: Path, *,
          parent_hash: str = multi.PHYSICAL_GD07_HASH,
          expected_identity: str = v7.DEVICE_IDENTITY_SHA256) -> dict:
    """Run one read-only probe, remove exactly its RAM Python variable."""
    if journal_dir.exists():
        raise RuntimeError("cleanup trial journal already exists; do not replay")
    journal_dir.mkdir(parents=True)
    backend = backend_factory(journal_dir)
    journal = v7.Journal(journal_dir / "cleanup-trial.jsonl")
    with v7.stage_lock(journal_dir):
        journal.bind(expected_identity)
        journal.record("audited_parent_bound", parent_hash=parent_hash,
                       operation="GDNEXT72_read_and_RAM_cleanup_only")
        v7.checked_identity(backend.info(), expected_identity)
        before = parse_directory(backend.call("--list-files"))
        if backend.ram_python_names() or any(row[0] == "GDNEXT" for row in before):
            raise RuntimeError("GDNEXT cleanup trial needs an empty RAM Python directory")
        journal.record("directory_before", sha256=v7.digest(json.dumps(before).encode()))
        result = backend.run_program(v7.PACKAGE / "GDNEXT.py", "GDNEXT",
                                     "v7-cleanup-trial-GDNEXT")
        observed = decode_status(result)
        journal.record("probe_result", status=observed, screenshot=str(result),
                       sha256=v7.digest(result.read_bytes()))
        if observed != 72:
            raise RuntimeError(f"cleanup trial expected GDNEXT 72, got {observed}")
        during = parse_directory(backend.call("--list-files"))
        added = set(during) - set(before)
        if (len(added) != 1 or len(during) != len(before) + 1 or
                next(iter(added))[0] != "GDNEXT" or
                next(iter(added))[1] != 15 or
                next(iter(added))[3] != "RAM" or
                backend.ram_python_names() != ["GDNEXT"]):
            raise RuntimeError("read-only probe changed more than the GDNEXT RAM program")
        v7.checked_identity(backend.info(), expected_identity)
        if (v7.digest(result.read_bytes()) != journal.events()[-1]["sha256"] or
                decode_status(result) != 72):
            raise RuntimeError("read-only result changed before RAM cleanup")
        journal.record("exact_name_cleanup_started", name="GDNEXT")
        backend.cleanup("GDNEXT")
        after = parse_directory(backend.call("--list-files"))
        v7.checked_identity(backend.info(), expected_identity)
        if after != before or backend.ram_python_names():
            raise RuntimeError("RAM cleanup did not restore the original directory")
        journal.record("cleanup_boundary_ok", status=72, name="GDNEXT",
                       directory_sha256=v7.digest(json.dumps(after).encode()))
    return {"mode": "read-only exact-name RAM cleanup trial",
            "GDNEXT": 72, "parent_hash": parent_hash,
            "journal_hash": journal.events()[-1]["hash"],
            "flash_writer_used": False, "journal": str(journal.path)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trial-cleanup", action="store_true",
                        help="run one read-only probe and exact-name RAM deletion")
    parser.add_argument("--port", help="only COM4 is accepted for the read-only trial")
    parser.add_argument("--journal-dir", type=Path)
    args = parser.parse_args()
    metadata = v7.package()
    multi.reviewed_physical_gd07_parent(metadata)
    if not args.trial_cleanup and args.port is None and args.journal_dir is None:
        print(json.dumps({"mode": "offline read-only cleanup trial plan",
                          "parent_hash": multi.PHYSICAL_GD07_HASH,
                          "expected_GDNEXT": 72, "flash_writer_enabled": False}, indent=2))
        return
    if not args.trial_cleanup or args.port != "COM4" or args.journal_dir is None:
        parser.error("read-only trial requires --trial-cleanup --port COM4 and a new journal directory")
    directory = args.journal_dir.resolve()
    allowed = (ROOT / ".build/usb-control").resolve()
    if not directory.is_relative_to(allowed) or directory == allowed:
        parser.error("journal directory must be a new child of .build/usb-control")
    print(json.dumps(trial(lambda where: v7.DesktopUsb(args.port, where),
                           directory), indent=2))


if __name__ == "__main__":
    main()
