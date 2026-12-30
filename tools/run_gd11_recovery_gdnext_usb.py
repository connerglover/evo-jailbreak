"""One-use physical, read-only GDNEXT after GD11ST RAM cleanup."""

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
CLEANUP = BASE / "v7-gd11st-ram-cleanup-2026-12-30-a"
OUTPUT = BASE / "v7-gd11-recovery-gdnext-2026-12-30-a"
JOURNAL_SHA = "0a2ab22b5258930adc6de8fee9ab3df6684fc6a84930fab658b6dc8ecdafd4fd"
WRITER_INTENT_SHA = "41a8588bb0ba644b670de2d08107ece160864c35f01533ffee8c6144db779efe"
CLEANUP_BOUNDARY_SHA = "0a0e8ed3a7926c3fd8b20af6f93ec652c20e45c2bc1cbbb7b506de8e124971fd"
CLEANUP_DIRECTORY_SHA = "bbe27206caea2121e58bba6be1472b105342a4fd5cfa2309670865e84d874501"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    if OUTPUT.exists():
        raise RuntimeError("GD11 recovery GDNEXT already claimed; do not retry")
    if (sha(ORIGINAL / "v7-GD11.jsonl") != JOURNAL_SHA or
            sha(ORIGINAL / "GD11-writer-intent.json") != WRITER_INTENT_SHA or
            sha(CLEANUP / "boundary-ok.json") != CLEANUP_BOUNDARY_SHA or
            sha(CLEANUP / "after-directory.txt") != CLEANUP_DIRECTORY_SHA):
        raise RuntimeError("GD11 writer evidence or RAM cleanup changed")
    metadata = v7.package()  # Pin every source-generated v7 file; no USB call.
    program = v7.PACKAGE / "GDNEXT.py"
    if sha(program) != v7.GDNEXT_SHA256 or 11 not in metadata["by_index"]:
        raise RuntimeError("GDNEXT or v7 package changed")

    backend = v7.DesktopUsb("COM4", OUTPUT)
    info = backend.info()
    v7.checked_identity(info)
    before_text = backend.call("--list-files")
    before = parse_directory(before_text)
    cleaned = parse_directory((CLEANUP / "after-directory.txt").read_text(encoding="utf-8"))
    if before != cleaned or any(kind == 15 and place == "RAM"
                               for _, kind, _, place in before):
        raise RuntimeError("device directory changed or RAM Python is occupied")

    OUTPUT.mkdir(parents=True, exist_ok=False)
    (OUTPUT / "before-info.txt").write_text(info, encoding="utf-8")
    (OUTPUT / "before-directory.txt").write_text(before_text, encoding="utf-8")
    marker = OUTPUT / "probe-intent.json"
    descriptor = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump({"operation": "one read-only GDNEXT transfer and run",
                   "original_journal_sha256": JOURNAL_SHA,
                   "original_writer_intent_sha256": WRITER_INTENT_SHA,
                   "cleanup_boundary_sha256": CLEANUP_BOUNDARY_SHA,
                   "program_sha256": v7.GDNEXT_SHA256,
                   "device_identity_sha256": v7.DEVICE_IDENTITY_SHA256},
                  stream, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())

    # No retry after any transfer, screenshot, decode, or serial failure.
    try:
        screen = backend.run_program(program, "GDNEXT", "v7-GD11-recovery-status")
        status = decode(screen)
        (OUTPUT / "result.json").write_text(json.dumps({
            "GDNEXT": status, "screenshot": str(screen),
            "screenshot_sha256": sha(screen), "flash_writer_used": False,
            "RAM_program_left_for_review": "GDNEXT"}, indent=2), encoding="utf-8")
        print(f"GD11_RECOVERY_GDNEXT {status}")
        if status != 75:
            raise RuntimeError("GD11 recovery status is not the erased-target companion 75")
    except Exception as exc:
        (OUTPUT / "failure.txt").write_text(str(exc), encoding="utf-8")
        raise


if __name__ == "__main__":
    main()
