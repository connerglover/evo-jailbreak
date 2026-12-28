"""Match a physical EVHAA export to the saved user files and SmartPad fixture."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct

from decode_archive_data_hashes import decode
from validate_archive_data_hashes import fnv


def expected_smartpad_hashes(flash_path: Path, records: list[dict]) -> list[str]:
    flash = flash_path.read_bytes()
    result = []
    for index, (header_address, length) in enumerate(
            ((0x00FC3F98, 1536), (0x00FC396C, 512)), start=10):
        header = flash[16 + header_address:16 + header_address + 44]
        if (header[:4] != b"2TE#" or header[4] != 255 or
                struct.unpack_from("<I", header, 16)[0] != length or
                records[index]["header_vma"] != f"0x{header_address:08x}" or
                records[index]["header_fnv1a32"] != f"0x{fnv(header):08x}"):
            raise ValueError("corrected SmartPad fixture changed")
        start = header_address - ((length + 3) & ~3)
        result.append(f"0x{fnv(flash[16 + start + 8:16 + start + length]):08x}")
    return result


def verify(list_path: Path, count: int, expected_fnv: int,
           inventory_path: Path, exports_path: Path,
           smartpad_flash: Path) -> dict:
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    exports = json.loads(exports_path.read_text(encoding="utf-8"))
    decoded = decode(list_path, count, expected_fnv)
    if (inventory["record_count"] != 12 or
            count != 12 or
            decoded["next_header_vma"] != inventory["next_header_vma"] or
            exports["inventory_fnv1a32"] != inventory["inventory_fnv1a32"] or
            not exports["export_checksums_and_metadata_match_inventory"] or
            [item["record_index"] for item in exports["exports"]] != list(range(10))):
        raise ValueError("physical hash list, inventory, and exports do not align")
    expected = [item["payload_fnv1a32"] for item in exports["exports"]]
    expected += expected_smartpad_hashes(smartpad_flash, inventory["records"])
    actual = decoded["record_payload_fnv1a32"]
    if actual != expected:
        mismatch = [i for i, (a, b) in enumerate(zip(actual, expected)) if a != b]
        raise ValueError(f"current Archive data differs at record indices {mismatch}")
    return {"record_count": count,
            "inventory_fnv1a32": inventory["inventory_fnv1a32"],
            "data_hash_list_fnv1a32": decoded["list_fnv1a32"],
            "data_hash_file_sha256": decoded["source"]["file_sha256"],
            "all_ten_exported_user_records_match_current_flash_payloads": True,
            "both_smartpad_records_match_corrected_installer_fixture": True,
            "scope": "owner-run read-only data hash probe compared with WebTILP exports and synthetic expected SmartPad bytes"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("list_file", type=Path)
    parser.add_argument("--count", type=int, required=True)
    parser.add_argument("--expected-fnv", type=lambda value: int(value, 0), required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--exports", type=Path, required=True)
    parser.add_argument("--smartpad-flash", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = verify(args.list_file.resolve(), args.count, args.expected_fnv,
                    args.inventory.resolve(), args.exports.resolve(),
                    args.smartpad_flash.resolve())
    encoded = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(encoded, encoding="utf-8")
    print(encoded)


if __name__ == "__main__":
    main()
