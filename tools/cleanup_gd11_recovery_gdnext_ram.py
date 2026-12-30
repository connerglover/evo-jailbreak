"""One-use RAM-only cleanup of the reviewed GD11 recovery GDNEXT probe."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from audit_launcher_registry import ROOT
from preflight_resident_v6_usb import parse_directory
import run_resident_v7_usb as v7
from usb_client import UsbTransport


BASE = ROOT / ".build/usb-control"
ORIGINAL = BASE / "v7-hardware-probe-2026-12-29-a"
STATUS = BASE / "v7-gd11-recovery-gdnext-2026-12-30-a"
BACKUP = BASE / "v7-gd11-recovery-archive-2026-12-30-a"
OUTPUT = BASE / "v7-gd11-recovery-gdnext-cleanup-2026-12-30-a"
JOURNAL_SHA = "0a2ab22b5258930adc6de8fee9ab3df6684fc6a84930fab658b6dc8ecdafd4fd"
WRITER_INTENT_SHA = "41a8588bb0ba644b670de2d08107ece160864c35f01533ffee8c6144db779efe"
STATUS_RESULT_SHA = "1e99a7ccb7e2b6109377516624f5ffddcf3a379ea27bbdabe02f91599757e961"
BACKUP_RESULT_SHA = "a61bade36d4855162d1b6769a67a1af861a7bffab684c4e13ae260e12ebb45a0"
BACKUP_DIRECTORY_SHA = "5686156ecbf9177818dcf73e3baf8b3fad13972ba05bb86ad5397bae1683a684"
ENTRY = ("GDNEXT", 15, 5560, "RAM")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_once(path: Path, value: str) -> None:
    with path.open("x", encoding="utf-8") as stream:
        stream.write(value)


def main() -> None:
    if OUTPUT.exists():
        raise RuntimeError("GD11 recovery GDNEXT cleanup already claimed")
    if (sha(ORIGINAL / "v7-GD11.jsonl") != JOURNAL_SHA or
            sha(ORIGINAL / "GD11-writer-intent.json") != WRITER_INTENT_SHA or
            sha(STATUS / "result.json") != STATUS_RESULT_SHA or
            sha(BACKUP / "result.json") != BACKUP_RESULT_SHA or
            sha(BACKUP / "before-directory.txt") != BACKUP_DIRECTORY_SHA):
        raise RuntimeError("GD11 recovery or original writer evidence changed")
    status = json.loads((STATUS / "result.json").read_text(encoding="utf-8"))
    backup = json.loads((BACKUP / "result.json").read_text(encoding="utf-8"))
    if status.get("GDNEXT") != 75 or backup.get("visible_archive_exports_match") != 13:
        raise RuntimeError("GD11 recovery status or backup did not pass")
    prior = parse_directory((BACKUP / "before-directory.txt").read_text(encoding="utf-8"))
    if [row for row in prior if row[1] == 15 and row[3] == "RAM"] != [ENTRY]:
        raise RuntimeError("saved backup directory does not contain only GDNEXT in RAM")

    transport = UsbTransport("COM4", OUTPUT)
    info = transport.call("--get-info")
    v7.checked_identity(info)
    before_text = transport.call("--list-files")
    before = parse_directory(before_text)
    if before != prior:
        raise RuntimeError("device directory changed since Archive verification")

    OUTPUT.mkdir(parents=True, exist_ok=False)
    save_once(OUTPUT / "before-info.txt", info)
    save_once(OUTPUT / "before-directory.txt", before_text)
    marker = OUTPUT / "ram-cleanup-intent.json"
    descriptor = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump({"action": "delete exactly GDNEXT type 15 from RAM once",
                   "original_journal_sha256": JOURNAL_SHA,
                   "original_writer_intent_sha256": WRITER_INTENT_SHA,
                   "status_result_sha256": STATUS_RESULT_SHA,
                   "backup_result_sha256": BACKUP_RESULT_SHA,
                   "before_directory_sha256": sha(OUTPUT / "before-directory.txt")},
                  stream, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        save_once(OUTPUT / "delete-result.txt",
                  transport.call("--delete-file", "GDNEXT", "15"))
        after_info = transport.call("--get-info")
        after_text = transport.call("--list-files")
        save_once(OUTPUT / "after-info.txt", after_info)
        save_once(OUTPUT / "after-directory.txt", after_text)
        v7.checked_identity(after_info)
        if parse_directory(after_text) != tuple(row for row in prior if row != ENTRY):
            raise RuntimeError("post-cleanup directory differs beyond GDNEXT")
        if (sha(ORIGINAL / "v7-GD11.jsonl") != JOURNAL_SHA or
                sha(ORIGINAL / "GD11-writer-intent.json") != WRITER_INTENT_SHA):
            raise RuntimeError("original ambiguous writer evidence changed")
        save_once(OUTPUT / "boundary-ok.json", json.dumps({
            "removed": "GDNEXT type=15 RAM", "archive_unchanged_in_directory": True,
            "flash_writer_used": False}, sort_keys=True))
        print("GDNEXT_RAM_CLEANUP_OK")
    except Exception as exc:
        save_once(OUTPUT / "failure.txt", str(exc))
        raise


if __name__ == "__main__":
    main()
