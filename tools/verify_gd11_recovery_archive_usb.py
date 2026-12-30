"""One-use read-only export comparison of the 13 visible Archive variables."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from audit_launcher_registry import ROOT
from preflight_resident_v6_usb import parse_directory
from resident_status_ocr import decode
import run_resident_v7_usb as v7


BASE = ROOT / ".build/usb-control"
ORIGINAL = BASE / "v7-hardware-probe-2026-12-29-a"
STATUS = BASE / "v7-gd11-recovery-gdnext-2026-12-30-a"
OUTPUT = BASE / "v7-gd11-recovery-archive-2026-12-30-a"
JOURNAL_SHA = "0a2ab22b5258930adc6de8fee9ab3df6684fc6a84930fab658b6dc8ecdafd4fd"
WRITER_INTENT_SHA = "41a8588bb0ba644b670de2d08107ece160864c35f01533ffee8c6144db779efe"
STATUS_RESULT_SHA = "1e99a7ccb7e2b6109377516624f5ffddcf3a379ea27bbdabe02f91599757e961"
STATUS_SCREEN_SHA = "2a4062c43894fc8a206aca432ff8ad02e2df718cc432c01e009713a6b179015a"
STATUS_EVENTS_SHA = "b19563e59bd03e6ea39d8fea2601bccf6ce21fc961bde805794afb36628303e1"
STATUS_INTENT_SHA = "56cb54525293d96e39b95a34922910200f3dc726fcf92d278e6ee1e4b3788358"
STATUS_BEFORE_DIRECTORY_SHA = "bbe27206caea2121e58bba6be1472b105342a4fd5cfa2309670865e84d874501"
RAM_ENTRY = ("GDNEXT", 15, 5560, "RAM")


class ArchiveReadOnlyUsb(v7.DesktopUsb):
    # Large image exports exceeded the default 30 seconds in earlier checks.
    read_only_get_file_timeout_seconds = 90


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    if OUTPUT.exists():
        raise RuntimeError("GD11 Archive export comparison already claimed")
    if (sha(ORIGINAL / "v7-GD11.jsonl") != JOURNAL_SHA or
            sha(ORIGINAL / "GD11-writer-intent.json") != WRITER_INTENT_SHA):
        raise RuntimeError("original ambiguous writer evidence changed")
    for name, expected in (("result.json", STATUS_RESULT_SHA),
                           ("events.jsonl", STATUS_EVENTS_SHA),
                           ("probe-intent.json", STATUS_INTENT_SHA),
                           ("before-directory.txt", STATUS_BEFORE_DIRECTORY_SHA)):
        if sha(STATUS / name) != expected:
            raise RuntimeError(f"GDNEXT evidence {name} changed")
    result = json.loads((STATUS / "result.json").read_text(encoding="utf-8"))
    screen = Path(result["screenshot"])
    if (result.get("GDNEXT") != 75 or result.get("flash_writer_used") is not False
            or result.get("RAM_program_left_for_review") != "GDNEXT"
            or screen.resolve().parent != STATUS.resolve()
            or sha(screen) != STATUS_SCREEN_SHA
            or result.get("screenshot_sha256") != STATUS_SCREEN_SHA
            or decode(screen) != 75):
        raise RuntimeError("saved GDNEXT 75 evidence changed")

    metadata = v7.package()
    backend = ArchiveReadOnlyUsb("COM4", OUTPUT)
    info = backend.info()
    v7.checked_identity(info)
    before_text = backend.call("--list-files")
    before = parse_directory(before_text)
    prior = parse_directory((STATUS / "before-directory.txt").read_text(encoding="utf-8"))
    if before != tuple(sorted(prior + (RAM_ENTRY,))):
        raise RuntimeError("device directory changed beyond GDNEXT RAM program")

    OUTPUT.mkdir(parents=True, exist_ok=False)
    (OUTPUT / "before-info.txt").write_text(info, encoding="utf-8")
    (OUTPUT / "before-directory.txt").write_text(before_text, encoding="utf-8")
    marker = OUTPUT / "export-intent.json"
    descriptor = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump({"operation": "one 13-variable read-only export comparison",
                   "original_journal_sha256": JOURNAL_SHA,
                   "original_writer_intent_sha256": WRITER_INTENT_SHA,
                   "status_result_sha256": STATUS_RESULT_SHA,
                   "device_identity_sha256": v7.DEVICE_IDENTITY_SHA256},
                  stream, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        if not backend.verify_visible_backup((), metadata["wrappers"]):
            raise RuntimeError("13 visible Archive exports differ")
        after = parse_directory(backend.call("--list-files"))
        if after != before or sha(ORIGINAL / "v7-GD11.jsonl") != JOURNAL_SHA or \
                sha(ORIGINAL / "GD11-writer-intent.json") != WRITER_INTENT_SHA:
            raise RuntimeError("device directory or original GD11 evidence changed")
        (OUTPUT / "result.json").write_text(json.dumps({
            "visible_archive_exports_match": 13,
            "directory_unchanged": True, "flash_writer_used": False,
            "RAM_program_left_for_review": "GDNEXT"}, indent=2), encoding="utf-8")
        print("GD11_ARCHIVE_BACKUP 13 OK")
    except Exception as exc:
        (OUTPUT / "failure.txt").write_text(str(exc), encoding="utf-8")
        raise


if __name__ == "__main__":
    main()
