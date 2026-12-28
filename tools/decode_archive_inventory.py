"""Decode an exported EVIAB Evo list and verify its printed fingerprint."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from decode_archive_record_backup import decode_list


def decode(path: Path, count: int, expected_fnv: int) -> dict:
    values, source = decode_list(path, 3 + 6 * count)
    if values[:2] != [0x455649, count]:
        raise ValueError("wrong inventory marker or record count")
    digest = 2166136261
    for value in values:
        for shift in (0, 8, 16):
            digest = ((digest ^ ((value >> shift) & 255)) * 16777619) & 0xffffffff
    if digest != expected_fnv:
        raise ValueError(f"inventory fingerprint mismatch: {digest:#x}")
    records = []
    for index in range(count):
        address, length, kind, status, low, high = values[3 + 6 * index:9 + 6 * index]
        if (not 0x680000 <= address <= 0xFFFFD4 or
                not 32 <= length <= 0x980000 or
                status != 255 or kind > 255 or high > 65535 or low > 65535):
            raise ValueError(f"record {index} has invalid fields")
        records.append({"index": index, "header_vma": f"0x{address:08x}",
                        "data_bytes": length, "type": kind, "status": status,
                        "header_fnv1a32": f"0x{(high << 16 | low):08x}"})
    cursor = 0xFFFFD4
    for record in records:
        if int(record["header_vma"], 16) != cursor:
            raise ValueError("Archive header chain has a gap")
        cursor -= ((record["data_bytes"] + 3) & ~3) + 44
    if cursor != values[2]:
        raise ValueError("reported free address does not match record sizes")
    return {"source": source, "record_count": count,
            "next_header_vma": f"0x{cursor:08x}",
            "inventory_fnv1a32": f"0x{digest:08x}", "records": records}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("list_file", type=Path)
    parser.add_argument("--count", type=int, required=True)
    parser.add_argument("--expected-fnv", type=lambda value: int(value, 0), required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = decode(args.list_file.resolve(), args.count, args.expected_fnv)
    encoded = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(encoded, encoding="utf-8")
    print(encoded)


if __name__ == "__main__":
    main()
