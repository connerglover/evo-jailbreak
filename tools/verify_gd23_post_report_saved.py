"""Audit saved GD23 post-report USB evidence without opening a device.

The owner reported GDBLOCK 44 in conversation, but no block-result photo was
saved. This tool verifies the independent files around that report and never
turns the text report into a GD23 completion certificate.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from audit_launcher_registry import ROOT
from plan_v7_gd19_dual_dispatch import BASELINE_NAMES, physical_baselines, read_bundle, sha
from preflight_resident_v6_usb import BASELINE_INDEX, baseline, parse_directory
from resident_status_ocr import decode as decode_status
import reconcile_gd23_ambiguous_candidate as original
import run_resident_v7_usb as v7
from usb_client import load_client
import verify_gd23_assisted_transfer_export as transfer


POST = ROOT / ".build/usb-control/gd23-post-gdblock44-readonly-2026-12-31-a"
SUMMARY_SHA256 = "d60ab41fd6520da67fccf98f9e2e41ed3dd712bfc8606933da483bfc3b4353c9"
DIRECTORY_SHA256 = "9b2c4bf73808c6aba86cfce4dbe842927bde534ccbc95d278176b972d58763bc"
STATUS_PHOTO = ROOT / ".build/usb-control/gd23-assisted-status-2026-12-30-a/owner-GDNEXT88.png"
STATUS_PHOTO_SHA256 = "0f97a1b34f858735a60f50f3fc8962b82579e096dc81531d3a4a44d57a276782"


def verify(post: Path = POST, *, pin_post: bool = True) -> dict:
    """Check raw saved exports, directory and one-use history; no USB calls."""
    if original.inspect_saved_ambiguity()["state"] != "AWAITING_READBACK":
        raise RuntimeError("GD23 writer ambiguity changed")
    transfer_proof = transfer.verify()
    if transfer_proof["status"] != "SAVED_RAM_EXPORT_MATCHES_SOURCE":
        raise RuntimeError("saved GDBK23 source/export reconciliation differs")
    if (sha(STATUS_PHOTO.read_bytes()) != STATUS_PHOTO_SHA256 or
            decode_status(STATUS_PHOTO) != 88):
        raise RuntimeError("saved owner GDNEXT88 photo differs")

    summary_path = post / "summary.json"
    directory_path = post / "directory.txt"
    if pin_post and (sha(summary_path.read_bytes()) != SUMMARY_SHA256 or
                     sha(directory_path.read_bytes()) != DIRECTORY_SHA256):
        raise RuntimeError("post-report USB evidence differs from reviewed files")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    directory = parse_directory(directory_path.read_text(encoding="utf-8"))
    earlier = parse_directory((transfer.PASSIVE / "directory.txt").read_text(encoding="utf-8"))
    if directory != earlier or [row for row in directory if row[1] == 15 and row[3] == "RAM"] != \
            [("GDBK23", 15, 4404, "RAM")]:
        raise RuntimeError("post-report directory does not retain only GDBK23 in Python RAM")

    client = load_client()
    index = baseline(BASELINE_INDEX, client)
    expected = physical_baselines(read_bundle())
    exports_dir = post / "exports"
    if (set(index) != set(BASELINE_NAMES) or set(expected) != set(BASELINE_NAMES) or
            {p.name for p in exports_dir.iterdir()} !=
            {item["filename"] for item in index.values()}):
        raise RuntimeError("post-report export set differs from 13 physical baselines")
    exports = []
    for name, item in sorted(index.items()):
        raw = (exports_dir / item["filename"]).read_bytes()
        if (raw != expected[name] or len(raw) != item["bytes"] or
                sha(raw) != item["sha256"] or
                client.evo_checksum(raw[:-2]) != int.from_bytes(raw[-2:], "big")):
            raise RuntimeError(f"post-report Archive export differs: {name}")
        exports.append({"name": name, "bytes": len(raw), "sha256": sha(raw)})
    if (summary.get("os") != "7.1.0.4421" or
            summary.get("product") != "TI-84 Evo (23)" or
            summary.get("device_identity_sha256") != v7.DEVICE_IDENTITY_SHA256 or
            summary.get("visible_exports") != exports or
            summary.get("total_export_bytes") != sum(item["bytes"] for item in exports) or
            summary.get("usb_commands") !=
            ["--get-info", "--list-files", *(["--get-file"] * 13),
             "--list-files", "--get-info"]):
        raise RuntimeError("post-report USB summary differs from raw exports or pinned device")
    return {"state": "POST_REPORT_FILES_MATCH",
            "GDNEXT_photo": 88,
            "GDBLOCK_owner_text": "reported 44; no saved screen capture",
            "GDBK23_source_export_sha256": transfer.EXPORT_SHA256,
            "post_report_archive_exports": len(exports),
            "post_report_directory_sha256": sha(directory_path.read_bytes()),
            "GD23_physical_completion": "PROVISIONAL",
            "GD24_authorized": False,
            "scope": "saved files only; no USB, probe replay, RAM deletion, or flash writer"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    print(json.dumps(verify(), indent=2))


if __name__ == "__main__":
    main()
