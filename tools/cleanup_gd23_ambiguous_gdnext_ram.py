"""One-use, exact-name RAM cleanup for interrupted GD23 postflight.

The default command reports status without opening a USB port. A physical
delete requires an exact reviewed port and arm token. Disposable fake calls
exercise the same preflight, one-use intent, and after-directory checks.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

from audit_launcher_registry import ROOT
from preflight_resident_v6_usb import parse_directory
from resident_status_ocr import decode as decode_status
import reconcile_gd23_ambiguous_candidate as original
import run_gd11_recovery_physical_candidate as recovery
import run_resident_v7_usb as v7
from usb_client import UsbTransport


PHYSICAL_CLEANUP_ENABLED = True
ARM_TOKEN = "GD23-GDNEXT-RAM-CLEANUP-ONE-USE-bf76db4bb20785b5-9e4665af3a2de26b"
PASSIVE = ROOT / ".build/usb-control/gd23-passive-recovery-2026-12-30-a"
OUTPUT = ROOT / ".build/usb-control/gd23-gdnext-ram-cleanup-2026-12-30-a"
INTENT = original.PHYSICAL_LOCK.parent / "GD23-gdnext-ram-cleanup-one-use-intent.json"
PASSIVE_HASHES = {
    "current-screen.png": "9e4665af3a2de26bcf2ab9d2b45868e50736f24fdc95f0ae69f3da596a7ccd4f",
    "device-info.txt": "dace3081b8afb4cd5bfa7b31707443c8d694ebd40f8ec7ff3ca3298644e5a5f4",
    "directory.txt": "5686156ecbf9177818dcf73e3baf8b3fad13972ba05bb86ad5397bae1683a684",
}
ENTRY = ("GDNEXT", 15, 5560, "RAM")
SOURCE_PINS = {
    "claim": original.CLAIM_SHA,
    "marker": original.MARKER_SHA,
    "lock": original.LOCK_SHA,
    "events": original.EVENTS_SHA,
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_once(path: Path, data: str) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    recovery.sync_directory(path.parent)


def saved_state() -> tuple[tuple[str, int, int, str], ...]:
    """Verify all reviewed inputs before trusting the passive directory."""
    if original.inspect_saved_ambiguity()["state"] != "AWAITING_READBACK":
        raise RuntimeError("original GD23 ambiguity state differs")
    for name, expected in PASSIVE_HASHES.items():
        if digest(PASSIVE / name) != expected:
            raise RuntimeError(f"saved GD23 passive {name} differs")
    if decode_status(PASSIVE / "current-screen.png") != 88:
        raise RuntimeError("saved passive screen is not GDNEXT88")
    v7.checked_identity((PASSIVE / "device-info.txt").read_text(encoding="utf-8"))
    prior = parse_directory((PASSIVE / "directory.txt").read_text(encoding="utf-8"))
    if ([row for row in prior if row[1] == 15 and row[3] == "RAM"] != [ENTRY] or
            sum(row[3] == "ARC" for row in prior) != 13):
        raise RuntimeError("passive directory is not sole RAM GDNEXT plus 13 Archive")
    return prior


def source_pins_unchanged() -> None:
    evidence = original.PHYSICAL_STAGE / "evidence"
    paths = {
        "claim": original.PHYSICAL_STAGE / "claim.json",
        "marker": evidence / "stage-marker.json",
        "lock": original.PHYSICAL_LOCK,
        "events": evidence / "events.jsonl",
    }
    if any(not path.is_file() or digest(path) != SOURCE_PINS[key]
           for key, path in paths.items()):
        raise RuntimeError("original GD23 claim, marker, lock, or event log changed")


def enter_once(*, port: str, arm_token: str, output: Path, intent: Path,
               transport_factory=UsbTransport, testing_guest: bool = False) -> dict:
    if testing_guest:
        if (port != "GUEST-NO-PORT" or output == OUTPUT or intent == INTENT or
                not output.resolve().is_relative_to((ROOT / ".build").resolve()) or
                not intent.resolve().is_relative_to((ROOT / ".build").resolve()) or
                output.resolve().is_relative_to(original.PHYSICAL_LOCK.parent.resolve()) or
                intent.resolve().is_relative_to(original.PHYSICAL_LOCK.parent.resolve())):
            raise RuntimeError("GD23 cleanup fake paths or port differ")
    elif (not PHYSICAL_CLEANUP_ENABLED or port != "COM4" or arm_token != ARM_TOKEN or
          output != OUTPUT or intent != INTENT or transport_factory is not UsbTransport):
        raise RuntimeError("physical GD23 RAM cleanup remains disabled")
    if output.exists() or intent.exists():
        raise RuntimeError("GD23 RAM cleanup already claimed; never replay")
    if not output.parent.is_dir() or not intent.parent.is_dir():
        raise RuntimeError("GD23 cleanup output or intent parent is missing")
    prior = saved_state()
    source_pins_unchanged()

    transport = transport_factory(port, output)
    before_info = transport.call("--get-info")
    identity = v7.checked_identity(before_info)
    before_text = transport.call("--list-files")
    if parse_directory(before_text) != prior:
        raise RuntimeError("fresh GD23 directory differs from pinned passive directory")
    source_pins_unchanged()
    if output.exists() or intent.exists():
        raise RuntimeError("GD23 cleanup path appeared during preflight")

    recovery.create_once(intent, {
        "kind": "GD23_gdnext_ram_cleanup_one_use_intent_v1",
        "operation": ["--delete-file", "GDNEXT", "15"],
        "original_evidence_sha256": SOURCE_PINS,
        "passive_sha256": PASSIVE_HASHES,
        "before_identity_sha256": identity,
        "before_directory_sha256": hashlib.sha256(before_text.encode()).hexdigest(),
        "testing_guest": testing_guest,
    })
    output.mkdir(exist_ok=False)
    recovery.sync_directory(output.parent)
    write_once(output / "before-info.txt", before_info)
    write_once(output / "before-directory.txt", before_text)
    try:
        write_once(output / "delete-result.txt",
                   transport.call("--delete-file", "GDNEXT", "15"))
        after_info = transport.call("--get-info")
        after_text = transport.call("--list-files")
        write_once(output / "after-info.txt", after_info)
        write_once(output / "after-directory.txt", after_text)
        if v7.checked_identity(after_info) != identity:
            raise RuntimeError("device identity changed after GD23 RAM cleanup")
        if parse_directory(after_text) != tuple(row for row in prior if row != ENTRY):
            raise RuntimeError("post-cleanup directory differs beyond GDNEXT")
        if saved_state() != prior:
            raise RuntimeError("saved GD23 evidence changed after RAM cleanup")
        source_pins_unchanged()
        result = {"kind": "GD23_gdnext_ram_cleanup_receipt_v1",
                  "removed": "GDNEXT type=15 RAM",
                  "before_directory_sha256": digest(output / "before-directory.txt"),
                  "after_directory_sha256": digest(output / "after-directory.txt"),
                  "one_use_intent_sha256": digest(intent),
                  "original_evidence_sha256": SOURCE_PINS,
                  "physical_run": not testing_guest}
        recovery.create_once(output / "boundary.json", result)
        return result
    except Exception as exc:
        write_once(output / "failure.txt", str(exc) + "\n")
        raise


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port")
    parser.add_argument("--arm-token")
    args = parser.parse_args(argv)
    if args.port is None and args.arm_token is None:
        print(json.dumps({"physical_cleanup_enabled": PHYSICAL_CLEANUP_ENABLED,
                          "physical_output_exists": OUTPUT.exists(),
                          "physical_intent_exists": INTENT.exists(),
                          "scope": "status only; no port opened"}, indent=2))
        return
    if not PHYSICAL_CLEANUP_ENABLED:
        parser.error("physical GD23 RAM cleanup remains disabled")
    if args.port != "COM4" or args.arm_token != ARM_TOKEN:
        parser.error("exact reviewed port and token required")
    print(json.dumps(enter_once(port=args.port, arm_token=args.arm_token,
                                output=OUTPUT, intent=INTENT), indent=2))


if __name__ == "__main__":
    main()
