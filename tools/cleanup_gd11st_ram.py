"""Remove only the finished GD11ST RAM probe after an ambiguous GD11 writer.

This is a one-use physical RAM cleanup, not a flash recovery or writer retry.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from audit_launcher_registry import ROOT
from preflight_resident_v6_usb import parse_directory
from resident_block_ocr import decode_block
import run_resident_v7_usb as v7
from usb_client import UsbTransport


BASE = ROOT / ".build/usb-control"
ORIGINAL = BASE / "v7-hardware-probe-2026-12-29-a"
PROBE = BASE / "v7-gd11-target-recovery-2026-12-30-a"
OUTPUT = BASE / "v7-gd11st-ram-cleanup-2026-12-30-a"
JOURNAL_SHA = "0a2ab22b5258930adc6de8fee9ab3df6684fc6a84930fab658b6dc8ecdafd4fd"
WRITER_INTENT_SHA = "41a8588bb0ba644b670de2d08107ece160864c35f01533ffee8c6144db779efe"
RESULT_SHA = "fe4ad6595b8815fbab29e4312a4e2456d488876f3a8b5bffe0e8efe3dadd4a43"
PROBE_INTENT_SHA = "9814a952dbc6ccd0413334219d53b5f69999dd25218aaf91a57c54a1d426591c"
PROBE_EVENTS_SHA = "9bbca6a5fe994c9b9d646b4249e0fec848c7f97fd9bf65f5d1c1fae61cc0ee1f"
BEFORE_DIRECTORY_SHA = "bbe27206caea2121e58bba6be1472b105342a4fd5cfa2309670865e84d874501"
SCREEN_SHA = "49936f9b5ef23d887516aa5614216dc37cf9d1563708bdf605c4ee81bc7d4f57"
ENTRY = ("GD11ST", 15, 2852, "RAM")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_once(path: Path, value: str) -> None:
    with path.open("x", encoding="utf-8") as stream:
        stream.write(value)


def verify_saved_evidence() -> tuple:
    if sha(ORIGINAL / "v7-GD11.jsonl") != JOURNAL_SHA or \
            sha(ORIGINAL / "GD11-writer-intent.json") != WRITER_INTENT_SHA:
        raise RuntimeError("original ambiguous GD11 evidence changed")
    for name, expected in (("result.json", RESULT_SHA),
                           ("probe-intent.json", PROBE_INTENT_SHA),
                           ("events.jsonl", PROBE_EVENTS_SHA),
                           ("before-directory.txt", BEFORE_DIRECTORY_SHA)):
        if sha(PROBE / name) != expected:
            raise RuntimeError(f"saved target probe {name} changed")
    result = json.loads((PROBE / "result.json").read_text(encoding="utf-8"))
    screen = Path(result["screenshot"])
    if (result.get("GDBLOCK") != 42 or result.get("flash_writer_used") is not False
            or result.get("RAM_program_left_for_review") != "GD11ST"
            or screen.resolve().parent != PROBE.resolve()
            or sha(screen) != SCREEN_SHA
            or result.get("screenshot_sha256") != SCREEN_SHA
            or decode_block(screen) != 42):
        raise RuntimeError("saved erased-target result differs")
    prior = parse_directory((PROBE / "before-directory.txt").read_text(encoding="utf-8"))
    if any(kind == 15 and location == "RAM" for _, kind, _, location in prior):
        raise RuntimeError("target probe did not begin with empty RAM Python")
    return prior


def main() -> None:
    # Claim the output directory only after all offline and live read-only gates.
    if OUTPUT.exists():
        raise RuntimeError("GD11ST cleanup already claimed; inspect, do not retry")
    prior = verify_saved_evidence()
    transport = UsbTransport("COM4", OUTPUT)
    info = transport.call("--get-info")
    v7.checked_identity(info)
    before_text = transport.call("--list-files")
    before = parse_directory(before_text)
    # Directory order is device-defined. Compare the complete multiset.
    if sorted(before) != sorted(prior + (ENTRY,)):
        raise RuntimeError("device directory differs beyond GD11ST")
    if [row for row in before if row[1] == 15 and row[3] == "RAM"] != [ENTRY]:
        raise RuntimeError("RAM Python directory is not exactly GD11ST")

    OUTPUT.mkdir(parents=True, exist_ok=False)
    save_once(OUTPUT / "before-info.txt", info)
    save_once(OUTPUT / "before-directory.txt", before_text)
    intent = {"action": "delete exactly GD11ST type 15 from RAM once",
              "original_journal_sha256": JOURNAL_SHA,
              "original_writer_intent_sha256": WRITER_INTENT_SHA,
              "target_result_sha256": RESULT_SHA,
              "before_directory_sha256": sha(OUTPUT / "before-directory.txt")}
    marker = OUTPUT / "ram-cleanup-intent.json"
    descriptor = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump(intent, stream, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())

    # One command only. Any timeout leaves an intent and requires review.
    try:
        save_once(OUTPUT / "delete-result.txt",
                  transport.call("--delete-file", "GD11ST", "15"))
        after_info = transport.call("--get-info")
        after_text = transport.call("--list-files")
        save_once(OUTPUT / "after-info.txt", after_info)
        save_once(OUTPUT / "after-directory.txt", after_text)
        v7.checked_identity(after_info)
        if sorted(parse_directory(after_text)) != sorted(prior):
            raise RuntimeError("post-cleanup directory differs beyond GD11ST")
        verify_saved_evidence()
        save_once(OUTPUT / "boundary-ok.json", json.dumps({
            "removed": "GD11ST type=15 RAM", "archive_unchanged_in_directory": True,
            "flash_writer_used": False}, sort_keys=True))
        print("GD11ST_RAM_CLEANUP_OK")
    except Exception as exc:
        save_once(OUTPUT / "failure.txt", str(exc))
        raise


if __name__ == "__main__":
    main()
