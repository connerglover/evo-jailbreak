"""Disabled one-use post-GDBK23 RAM cleanup; no writer or Python run.

Physical dispatch stays disabled until an owner GDBLOCK44 photo is pinned and
the exact source and fake controls receive independent review.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from audit_launcher_registry import ROOT
from plan_v7_gd19_dual_dispatch import BASELINE_NAMES, physical_baselines, read_bundle, sha
from preflight_resident_v6_usb import parse_directory
from resident_block_ocr import decode_block
import run_gd11_recovery_physical_candidate as recovery
import run_gd23_assisted_gdbk_transfer_candidate as transfer
import run_resident_v7_usb as v7
import verify_gd23_assisted_transfer_export as saved
from usb_client import UsbTransport


PHYSICAL_CLEANUP_ENABLED = False
OWNER_PHOTO = ROOT / ".build/usb-control/gd23-assisted-gdbk23-owner-result-2026-12-30-a.png"
OWNER_PHOTO_SHA256 = "REVIEW_REQUIRED"
OUTPUT = ROOT / ".build/usb-control/gd23-gdbk23-ram-cleanup-2026-12-30-a"
LOCK = transfer.LOCK.parent / "GD23-gdbk23-ram-cleanup-one-use-lock.json"
ENTRY = ("GDBK23", 15, 4404, "RAM")


def static_preflight(photo: Path, photo_sha256: str) -> tuple[dict, dict[str, bytes]]:
    proof = saved.verify()
    if (proof["status"] != "SAVED_RAM_EXPORT_MATCHES_SOURCE" or
            sha(photo.read_bytes()) != photo_sha256 or decode_block(photo) != 44):
        raise RuntimeError("saved transfer or owner GDBLOCK44 photo differs")
    return proof, physical_baselines(read_bundle())


def _check_directory(rows: tuple, baseline_rows: tuple) -> None:
    if (rows != tuple(sorted((*baseline_rows, ENTRY))) or
            [row for row in rows if row[1] == 15 and row[3] == "RAM"] != [ENTRY]):
        raise RuntimeError("GDBK23 is not the sole Python RAM row")


def _exports(transport, output: Path, label: str,
             rows: tuple, baseline: dict[str, bytes]) -> dict[str, str]:
    hashes = {}
    for name in BASELINE_NAMES:
        kind = next(t for n, t, _s, loc in rows if n == name and loc == "ARC")
        path = output / f"{label}-{name}.bin"
        transport.call("--get-file", name, str(kind), str(path))
        raw = path.read_bytes()
        if raw != baseline[name]:
            raise RuntimeError(f"fresh {label} Archive export {name} differs")
        hashes[name] = sha(raw)
    return hashes


def enter_once(*, port: str, token: str, output: Path, lock: Path,
               photo: Path, photo_sha256: str, transport_factory=UsbTransport,
               testing_guest: bool = False) -> dict:
    if testing_guest:
        if (port != "GUEST-NO-PORT" or output == OUTPUT or lock == LOCK or
                not output.resolve().is_relative_to((ROOT / ".build").resolve()) or
                not lock.resolve().is_relative_to((ROOT / ".build").resolve()) or
                output.resolve().is_relative_to(LOCK.parent.resolve()) or
                lock.resolve().is_relative_to(LOCK.parent.resolve())):
            raise RuntimeError("disposable cleanup paths or port differ")
    elif (not PHYSICAL_CLEANUP_ENABLED or port != "COM4" or token != "REVIEW_REQUIRED" or
          output != OUTPUT or lock != LOCK or photo != OWNER_PHOTO or
          photo_sha256 != OWNER_PHOTO_SHA256 or transport_factory is not UsbTransport):
        raise RuntimeError("physical GDBK23 cleanup remains disabled")
    if output.exists() or lock.exists():
        raise RuntimeError("GDBK23 cleanup already claimed; never replay")
    proof, baseline = static_preflight(photo, photo_sha256)
    saved_rows = parse_directory((saved.PASSIVE / "directory.txt").read_text())
    clean_rows = tuple(row for row in saved_rows if row != ENTRY)
    transport = transport_factory(port, output)
    before_info = transport.call("--get-info")
    identity = v7.checked_identity(before_info)
    before_text = transport.call("--list-files")
    before = parse_directory(before_text)
    _check_directory(before, clean_rows)
    if before != saved_rows:
        raise RuntimeError("fresh GDBK23 directory differs from saved export directory")
    if output.exists() or lock.exists():
        raise RuntimeError("cleanup claim appeared during preflight")
    recovery.create_once(lock, {
        "kind": "GD23_GDBK23_RAM_cleanup_one_use_lock_v1",
        "operation": ["--delete-file", "GDBK23", "15"],
        "spent_transfer_claim_sha256": proof["spent_claim_sha256"],
        "export_sha256": saved.EXPORT_SHA256,
        "owner_photo_sha256": photo_sha256,
        "identity_sha256": identity, "before_directory_sha256": sha(before_text.encode())})
    output.mkdir(exist_ok=False)
    recovery.sync_directory(output.parent)
    (output / "before-info.txt").write_text(before_info, encoding="utf-8")
    (output / "before-directory.txt").write_text(before_text, encoding="utf-8")
    try:
        first = _exports(transport, output, "before", before, baseline)
        if (v7.checked_identity(transport.call("--get-info")) != identity or
                parse_directory(transport.call("--list-files")) != before):
            raise RuntimeError("pre-cleanup device changed during exports")
        (output / "delete-result.txt").write_text(
            transport.call("--delete-file", "GDBK23", "15"), encoding="utf-8")
        after_info = transport.call("--get-info")
        after_text = transport.call("--list-files")
        (output / "after-info.txt").write_text(after_info, encoding="utf-8")
        (output / "after-directory.txt").write_text(after_text, encoding="utf-8")
        after = parse_directory(after_text)
        if v7.checked_identity(after_info) != identity or after != clean_rows:
            raise RuntimeError("post-cleanup identity or directory changed beyond GDBK23")
        second = _exports(transport, output, "after", after, baseline)
        if second != first:
            raise RuntimeError("13 Archive exports changed during RAM cleanup")
        result = {"kind": "GD23_GDBK23_RAM_cleanup_receipt_v1",
                  "removed": "GDBK23 type=15 RAM", "owner_GDBLOCK": 44,
                  "owner_photo_sha256": photo_sha256,
                  "export_sha256": saved.EXPORT_SHA256,
                  "before_directory_sha256": sha(before_text.encode()),
                  "after_directory_sha256": sha(after_text.encode()),
                  "archive_exports_before_after": 13,
                  "one_use_lock_sha256": sha(lock.read_bytes()),
                  "physical_run": not testing_guest}
        recovery.create_once(output / "receipt.json", result)
        return result
    except Exception as exc:
        (output / "failure.txt").write_text(str(exc) + "\n", encoding="utf-8")
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port")
    parser.add_argument("--token")
    args = parser.parse_args()
    if args.port is None and args.token is None:
        print(json.dumps({"physical_cleanup_enabled": PHYSICAL_CLEANUP_ENABLED,
                          "output_exists": OUTPUT.exists(), "lock_exists": LOCK.exists(),
                          "scope": "status only; no port opened"}, indent=2))
        return
    parser.error("physical GDBK23 cleanup remains disabled")


if __name__ == "__main__":
    main()
