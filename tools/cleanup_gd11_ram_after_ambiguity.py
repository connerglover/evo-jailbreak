"""One-use RAM-only cleanup after the ambiguous physical GD11 transfer."""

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
PASSIVE = BASE / "v7-gd11-passive-recovery-2026-12-30-a"
RECOVERY = BASE / "v7-gd11-ram-cleanup-2026-12-30-a"
ORIGINAL = BASE / "v7-hardware-probe-2026-12-29-a"
SCRIPT = ROOT / ".build/resident-distinct-postgc-candidate-v7/stage-11-data.py"
EXPECTED_JOURNAL_SHA = "0a2ab22b5258930adc6de8fee9ab3df6684fc6a84930fab658b6dc8ecdafd4fd"
EXPECTED_INTENT_SHA = "41a8588bb0ba644b670de2d08107ece160864c35f01533ffee8c6144db779efe"
EXPECTED_SCRIPT_SHA = "4880db21a8f53a1e42061ae0651be7af285348331dfa3b60131881289ddd329e"
EXPECTED_RAM_EXPORT_SHA = "aa0a873104ab8cc4da01fe8946c79425160cbc54683caa8dd1e42d75f6a4cf04"
EXPECTED_PASSIVE_INFO_SHA = "1f788b0fd48e93a2a5e2b456415632a11119321bbec70fdc73530b037926515c"
EXPECTED_PASSIVE_DIRECTORY_SHA = "dc2d47c394d81c7d678e1c014c0f6432fd872d8fa43c0b9206f71f1c80012f5d"
EXPECTED_PASSIVE_SCREEN_SHA = "b33b1f0f81d8bc0462ef0cb0e19ee77a6e584b054f198d04638c269176071a72"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_once(path: Path, data: str) -> None:
    with path.open("x", encoding="utf-8") as handle:
        handle.write(data)


def main() -> None:
    # The directory itself is a one-use claim. Never rerun after an error.
    if RECOVERY.exists():
        raise RuntimeError("GD11 RAM cleanup already claimed; inspect, do not retry")
    if sha(ORIGINAL / "v7-GD11.jsonl") != EXPECTED_JOURNAL_SHA:
        raise RuntimeError("ambiguous GD11 journal changed")
    if sha(ORIGINAL / "GD11-writer-intent.json") != EXPECTED_INTENT_SHA:
        raise RuntimeError("one-use GD11 writer intent changed")
    if sha(SCRIPT) != EXPECTED_SCRIPT_SHA:
        raise RuntimeError("packaged GD11 script changed")
    source = SCRIPT.read_bytes().replace(b"\r\n", b"\n")
    ram_export = PASSIVE / "GD11-ram-export.8py2"
    if sha(ram_export) != EXPECTED_RAM_EXPORT_SHA:
        raise RuntimeError("saved GD11 RAM export changed")
    exported = ram_export.read_bytes()
    if len(exported) != 3886 or exported[96:-4] != source:
        raise RuntimeError("saved GD11 RAM program differs from packaged source")
    if sha(PASSIVE / "device-info.txt") != EXPECTED_PASSIVE_INFO_SHA or sha(PASSIVE / "directory.txt") != EXPECTED_PASSIVE_DIRECTORY_SHA or sha(PASSIVE / "passive-screen-01.png") != EXPECTED_PASSIVE_SCREEN_SHA:
        raise RuntimeError("saved passive device evidence changed")
    saved = parse_directory((PASSIVE / "directory.txt").read_text(encoding="utf-8"))
    expected_entry = ("GD11", 15, 3808, "RAM")
    if saved.count(expected_entry) != 1:
        raise RuntimeError("saved directory does not contain exactly one GD11 RAM program")
    if not (PASSIVE / "passive-screen-01.png").is_file():
        raise RuntimeError("saved passive screenshot missing")

    transport = UsbTransport("COM4", RECOVERY)
    info = transport.call("--get-info")
    v7.checked_identity(info)
    before_text = transport.call("--list-files")
    before = parse_directory(before_text)
    if before != saved:
        raise RuntimeError("device directory changed since passive observation")
    if [r for r in before if r[1] == 15 and r[3] == "RAM"] != [expected_entry]:
        raise RuntimeError("RAM Python directory is not exactly GD11")

    RECOVERY.mkdir(parents=True, exist_ok=False)
    save_once(RECOVERY / "before-info.txt", info)
    save_once(RECOVERY / "before-directory.txt", before_text)
    intent = {
        "action": "delete exactly GD11 type 15 from RAM once",
        "journal_sha256": EXPECTED_JOURNAL_SHA,
        "writer_intent_sha256": EXPECTED_INTENT_SHA,
        "ram_export_sha256": EXPECTED_RAM_EXPORT_SHA,
        "before_directory_sha256": sha(RECOVERY / "before-directory.txt"),
    }
    marker = RECOVERY / "ram-cleanup-intent.json"
    fd = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(intent, handle, sort_keys=True)
        handle.flush()
        os.fsync(handle.fileno())

    # One command only. A timeout or error leaves the intent and no retry path.
    try:
        result = transport.call("--delete-file", "GD11", "15")
        save_once(RECOVERY / "delete-result.txt", result)
        after_info = transport.call("--get-info")
        after_text = transport.call("--list-files")
        save_once(RECOVERY / "after-info.txt", after_info)
        save_once(RECOVERY / "after-directory.txt", after_text)
        after = parse_directory(after_text)
        v7.checked_identity(after_info)
        if after != tuple(r for r in before if r != expected_entry):
            raise RuntimeError("post-cleanup directory differs beyond GD11")
        if sha(ORIGINAL / "v7-GD11.jsonl") != EXPECTED_JOURNAL_SHA or sha(ORIGINAL / "GD11-writer-intent.json") != EXPECTED_INTENT_SHA:
            raise RuntimeError("original GD11 writer evidence changed")
        save_once(RECOVERY / "boundary-ok.json", json.dumps({
            "removed": "GD11 type=15 RAM", "archive_unchanged_in_directory": True,
            "writer_used": False,
        }, sort_keys=True))
        print("GD11_RAM_CLEANUP_OK")
    except Exception as exc:
        save_once(RECOVERY / "failure.txt", str(exc))
        raise


if __name__ == "__main__":
    main()
