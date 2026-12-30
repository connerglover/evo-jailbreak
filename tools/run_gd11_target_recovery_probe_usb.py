"""One-use physical GD11 target read, after the separate RAM cleanup."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from audit_launcher_registry import ROOT
from preflight_resident_v6_usb import parse_directory
from resident_block_ocr import decode_block
import run_resident_v7_usb as v7


BASE = ROOT / ".build/usb-control"
ORIGINAL = BASE / "v7-hardware-probe-2026-12-29-a"
CLEANUP = BASE / "v7-gd11-ram-cleanup-2026-12-30-a"
OUTPUT = BASE / "v7-gd11-target-recovery-2026-12-30-a"
PROBE = ROOT / ".build/v7-gd11-target-state-probe/GD11ST.py"
JOURNAL_SHA = "0a2ab22b5258930adc6de8fee9ab3df6684fc6a84930fab658b6dc8ecdafd4fd"
INTENT_SHA = "41a8588bb0ba644b670de2d08107ece160864c35f01533ffee8c6144db779efe"
PROBE_SHA = "bfa05240669307b5d3702fd8abfaa073f23112e0d691cf9503a80f0be5d2313b"
CLEANUP_BOUNDARY_SHA = "f5ea2879f01c44371604f509a9b6d08cf3b764e747249fc4afe926c7e7ddd7a2"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    if OUTPUT.exists():
        raise RuntimeError("GD11 target probe already claimed; do not retry")
    if sha(ORIGINAL / "v7-GD11.jsonl") != JOURNAL_SHA or sha(ORIGINAL / "GD11-writer-intent.json") != INTENT_SHA:
        raise RuntimeError("original ambiguous GD11 evidence changed")
    if sha(CLEANUP / "boundary-ok.json") != CLEANUP_BOUNDARY_SHA:
        raise RuntimeError("GD11 RAM cleanup boundary changed")
    passive = parse_directory((BASE / "v7-gd11-passive-recovery-2026-12-30-a/directory.txt").read_text(encoding="utf-8"))
    cleaned = parse_directory((CLEANUP / "after-directory.txt").read_text(encoding="utf-8"))
    if passive.count(("GD11", 15, 3808, "RAM")) != 1 or cleaned != tuple(row for row in passive if row != ("GD11", 15, 3808, "RAM")):
        raise RuntimeError("GD11 RAM cleanup directory relationship changed")
    if sha(PROBE) != PROBE_SHA:
        raise RuntimeError("GD11 target probe changed")

    backend = v7.DesktopUsb("COM4", OUTPUT)
    info = backend.info()
    v7.checked_identity(info)
    before_text = backend.call("--list-files")
    before = parse_directory(before_text)
    if any(kind == 15 and location == "RAM" for _, kind, _, location in before):
        raise RuntimeError("RAM Python directory must be empty before GD11ST")
    if before != cleaned:
        raise RuntimeError("device directory changed after GD11 RAM cleanup")

    OUTPUT.mkdir(parents=True, exist_ok=False)
    (OUTPUT / "before-info.txt").write_text(info, encoding="utf-8")
    (OUTPUT / "before-directory.txt").write_text(before_text, encoding="utf-8")
    intent = {
        "operation": "one GD11ST Archive-read-only transfer and run",
        "device_identity_sha256": v7.DEVICE_IDENTITY_SHA256,
        "original_journal_sha256": JOURNAL_SHA,
        "original_writer_intent_sha256": INTENT_SHA,
        "probe_sha256": PROBE_SHA,
        "cleanup_boundary_sha256": sha(CLEANUP / "boundary-ok.json"),
    }
    marker = OUTPUT / "probe-intent.json"
    fd = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(intent, handle, sort_keys=True)
        handle.flush()
        os.fsync(handle.fileno())

    # Never retry after a transfer, screenshot, decode, or USB error.
    try:
        result = backend.run_program(PROBE, "GD11ST", "v7-GD11-target-state")
        status = decode_block(result)
        if status not in (42, 43, 44, 46, 47):
            raise RuntimeError(f"unexpected GD11 target status {status}")
        (OUTPUT / "result.json").write_text(json.dumps({
            "GDBLOCK": status,
            "screenshot": str(result),
            "screenshot_sha256": sha(result),
            "flash_writer_used": False,
            "RAM_program_left_for_review": "GD11ST",
        }, indent=2), encoding="utf-8")
        print(f"GD11_TARGET {status}")
    except Exception as exc:
        (OUTPUT / "failure.txt").write_text(str(exc), encoding="utf-8")
        raise


if __name__ == "__main__":
    main()
