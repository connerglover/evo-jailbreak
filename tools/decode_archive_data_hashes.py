"""Decode a WebTILP EVHAA list and check its printed fingerprint."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from decode_archive_record_backup import decode_list


def decode(path: Path, count: int, expected_fnv: int) -> dict:
    values, source = decode_list(path, 3 + 2 * count)
    if values[:2] != [0x455648, count]:
        raise ValueError("wrong Archive data hash marker or count")
    digest = 2166136261
    for value in values:
        for shift in (0, 8, 16):
            digest = ((digest ^ ((value >> shift) & 255)) * 16777619) & 0xffffffff
    if digest != expected_fnv:
        raise ValueError(f"data hash list fingerprint mismatch: {digest:#x}")
    hashes = [(values[3 + 2 * i + 1] << 16) | values[3 + 2 * i]
              for i in range(count)]
    return {"source": source, "record_count": count,
            "next_header_vma": f"0x{values[2]:08x}",
            "list_fnv1a32": f"0x{digest:08x}",
            "record_payload_fnv1a32": [f"0x{value:08x}" for value in hashes]}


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
