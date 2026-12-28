"""Check WebTILP exports against the physical Archive header inventory.

This verifies transfer checksums, names, types and lengths. The inventory
contains header hashes but no record-data hashes; a separate read-only data
hash probe is needed to prove each export matches its current flash bytes.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path

import cbor2

from decode_archive_record_backup import _checksum


def read_export(path: Path) -> tuple[dict, bytes, str, int]:
    raw = path.read_bytes()
    if len(raw) < 4 or _checksum(raw[:-2]) != int.from_bytes(raw[-2:], "big"):
        raise ValueError(f"{path}: bad Evo file checksum")
    stream = io.BytesIO(raw[:-2])
    envelope = cbor2.CBORDecoder(stream).decode()
    if stream.tell() != len(raw) - 2 or not isinstance(envelope, dict):
        raise ValueError(f"{path}: malformed CBOR envelope")
    metadata = envelope.get("metaData")
    data = envelope.get("data")
    if (not isinstance(metadata, dict) or not isinstance(data, bytes) or
            envelope.get("size") != len(data) or
            envelope.get("version") not in (1, 2) or
            metadata.get("flags") != 1 or metadata.get("version") != 1):
        raise ValueError(f"{path}: unexpected variable metadata")
    return metadata, data, hashlib.sha256(raw).hexdigest(), envelope["version"]


def verify(inventory: Path, directory: Path, retired_appvar: Path) -> dict:
    info = json.loads(inventory.read_text(encoding="utf-8"))
    records = info["records"]
    if (len(records) != 12 or
            [record["data_bytes"] for record in records[:7]] != [33609] * 7 or
            [record["type"] for record in records] !=
            [5] * 7 + [19, 19, 10, 17, 17] or
            info["next_header_vma"] != "0x00fc3740"):
        raise ValueError("expected the verified twelve-record physical layout")
    exported = []
    for index in range(10):
        if index < 7:
            name = f"Image{index + 1}"
            path = directory / f"{name}.8ca2"
            expected_type = 5
            expected_name = (0xE8B0 + index).to_bytes(2, "little") + b"\0\0"
        elif index < 9:
            name = "TI_DRAW" if index == 7 else "TI_IMAGE"
            path = directory / f"{name}.8mp2"
            expected_type = 18
            expected_name = b"".join(
                (0xE400 if char == "_" else 0xE800 + ord(char) - ord("A"))
                .to_bytes(2, "little") for char in name) + b"\0\0"
        else:
            name = "EzDcSave"
            path = directory / "EzDcSave.8xv2"
            expected_type = 8
            expected_name = None
        metadata, data, sha, envelope_version = read_export(path)
        if (metadata.get("type") != expected_type or
                envelope_version != (2 if index == 9 else 1) or
                (expected_name is not None and metadata.get("name") != expected_name) or
                len(data) + 8 != records[index]["data_bytes"]):
            raise ValueError(f"{name}: name, type, or size differs from Archive inventory")
        if index == 9 and data != retired_appvar.read_bytes()[8:500]:
            raise ValueError("current EasyData AppVar export differs from preserved older data")
        exported.append({"record_index": index, "name": name,
                         "external_type": expected_type,
                         "data_bytes": len(data), "sha256": sha,
                         "payload_fnv1a32": f"0x{fnv(data):08x}"})
    return {"inventory_fnv1a32": info["inventory_fnv1a32"],
            "exported_active_data_records": 10,
            "export_checksums_and_metadata_match_inventory": True,
            "easydata_export_matches_preserved_retired_data": True,
            "exports": exported,
            "scope": "WebTILP files match Archive header sizes/types; current flash data hashes still need read-only confirmation"}


def fnv(data: bytes) -> int:
    value = 2166136261
    for byte in data:
        value = ((value ^ byte) * 16777619) & 0xffffffff
    return value


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("exports", type=Path)
    parser.add_argument("retired_appvar", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = verify(args.inventory.resolve(), args.exports.resolve(),
                    args.retired_appvar.resolve())
    encoded = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(encoded, encoding="utf-8")
    print(encoded)


if __name__ == "__main__":
    main()
