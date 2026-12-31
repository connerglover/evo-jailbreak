"""Compare all 13 saved physical GD17 USB exports to the pinned guest Archive."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build_v7_gd17_dual_migration import SOURCE, SOURCE_SHA, PHYSICAL_GD17_SHA
from usb_client import load_client


BACKUPS = ROOT / ".build/usb-control/v7-data-after-gd12-2026-12-30-a/GD17/evidence"
NAMES = ("APPIMG", "EVCAPP", "ICOAPP", "EzDcSave", "TI_DRAW", "TI_IMAGE",
         *(f"Image{index}" for index in range(1, 8)))


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def compare(source: bytes, backup_dir: Path = BACKUPS,
            expected_sha: str | None = SOURCE_SHA) -> dict:
    if expected_sha is not None and digest(source) != expected_sha:
        raise RuntimeError("pinned post-GD17 guest source changed")
    users = [e for e in entries(source) if e.status == 255 and e.name != "GCFIXB"]
    if len(users) != 13:
        raise RuntimeError("guest source lacks 13 active user records")
    client = load_client()
    unmatched = {item.header: item for item in users}
    results = {}
    for name in NAMES:
        files = sorted(backup_dir.glob(f"baseline-{name}-*.bin"))
        if len(files) != 3:
            raise RuntimeError(f"{name} does not have three saved GD17 exports")
        raw = [path.read_bytes() for path in files]
        if any(value != raw[0] for value in raw[1:]):
            raise RuntimeError(f"{name} three physical exports differ")
        # Physical WebTILP framing stores two trailing bytes after the CBOR.
        obj = client.cbor_loads(raw[0][:-2], reject_duplicate_keys=True)
        payload = obj.get("data")
        if not isinstance(payload, bytes):
            raise RuntimeError(f"{name} export lacks binary data")
        exact = [item for item in unmatched.values()
                 if source[16 + item.data + 8:16 + item.data + item.length] == payload]
        if len(exact) == 1:
            item = exact[0]
        else:
            same_length = [item for item in unmatched.values()
                           if item.length == len(payload) + 8]
            if len(exact) != 0 or len(same_length) != 1:
                raise RuntimeError(f"{name} cannot be mapped to one guest record")
            item = same_length[0]
        unmatched.pop(item.header)
        guest_data = source[16 + item.data + 8:16 + item.data + item.length]
        differences = [{"offset": offset, "guest": prior, "physical": current}
                       for offset, (prior, current) in enumerate(zip(guest_data, payload))
                       if prior != current]
        header = source[16 + item.header:16 + item.header + 44]
        physical_name_tokens = obj["metaData"].get("name")
        if not isinstance(physical_name_tokens, bytes) or \
                physical_name_tokens.rstrip(b"\x00") != header[28:44].rstrip(b"\x00"):
            raise RuntimeError(f"{name} tokenized name differs from guest header")
        results[name] = {"physical_export_sha256": digest(raw[0]),
                         "physical_export_bytes": len(raw[0]),
                         "physical_payload_sha256": digest(payload),
                         "guest_payload_sha256": digest(guest_data),
                         "guest_archive_record_sha256": digest(
                             source[16 + item.data:16 + item.header + 44]),
                         "guest_archive_header_sha256": digest(header),
                         "guest_archive_header_vma": f"0x{item.header:08x}",
                         "archive_length": item.length,
                         "metadata_type": obj["metaData"].get("type"),
                         "guest_header_type": item.type_id,
                         "three_exports_equal": True,
                         "payload_differences": differences}
    if unmatched:
        raise RuntimeError("physical exports did not cover all guest user records")
    return {"guest_GD17_sha256": digest(source),
            "reviewed_physical_GD17_sha256": PHYSICAL_GD17_SHA,
            "physical_exports": 13, "copies_per_export": 3,
            "all_export_name_tokens_match_guest_headers": True,
            "raw_physical_headers_available": False,
            "records": dict(sorted(results.items())),
            "physical_payload_mismatches": {
                name: item["payload_differences"] for name, item in results.items()
                if item["payload_differences"]},
            "scope": "read-only saved physical exports versus pinned guest; no COM4"}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = compare(SOURCE.read_bytes())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"mismatches": result["physical_payload_mismatches"],
                      "evidence": str(args.output)}, indent=2))
