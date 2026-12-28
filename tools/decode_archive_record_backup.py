"""Reconstruct a retired Archive record from two exported Evo RAM lists.

This reads native .8xl2 files only. The output is local evidence; the script
does not communicate with a calculator or write its flash.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import struct

import cbor2


LIST_START = 0x00E5
LIST_END = 0x00D9
POSITIVE_INTEGER = 0x001F
RECORD_BYTES = 544
EXPECTED_PREFIX = bytes.fromhex(
    "00000000020a440008455a4401000000e801000018000000d001000000000000"
)


def _checksum(raw: bytes) -> int:
    adjusted = len(raw) - 3
    words = max(adjusted, 0) >> 1
    if adjusted & 1 and words:
        words -= 1
    value = 0
    for offset in range(0, words * 2, 2):
        value ^= raw[offset] | (raw[offset + 1] << 8)
    return value


def decode_list(path: Path, expected_count: int) -> tuple[list[int], dict]:
    raw = path.read_bytes()
    if len(raw) < 4 or _checksum(raw[:-2]) != int.from_bytes(raw[-2:], "big"):
        raise ValueError(f"{path}: Evo checksum mismatch")
    source = io.BytesIO(raw[:-2])
    envelope = cbor2.CBORDecoder(source).decode()
    if source.tell() != len(raw) - 2 or not isinstance(envelope, dict):
        raise ValueError(f"{path}: CBOR envelope has trailing data or wrong shape")
    metadata = envelope.get("metaData")
    if (not isinstance(metadata, dict) or metadata.get("type") != 1 or
            envelope.get("len") != expected_count or envelope.get("type") != 0):
        raise ValueError(f"{path}: unexpected list type or length")
    data = envelope.get("data")
    count = envelope.get("arraylen")
    if (not isinstance(data, bytes) or not isinstance(count, int) or
            count * 2 > len(data) or envelope.get("size") != len(data)):
        raise ValueError(f"{path}: malformed native list expression")
    words = struct.unpack_from(f"<{count}H", data)
    if not words or words[0] != LIST_START or words[-1] != LIST_END:
        raise ValueError(f"{path}: list markers missing")
    offset = 1
    values = []
    while offset < len(words) - 1:
        if words[offset] == 0 and words[offset + 1] == POSITIVE_INTEGER:
            values.append(0)
            offset += 2
            continue
        tag = words.index(POSITIVE_INTEGER, offset, len(words) - 1)
        limb_count = words[tag - 1]
        if limb_count < 1 or tag - offset != limb_count + 1:
            raise ValueError(f"{path}: unsupported integer expression")
        value = sum(words[offset + index] << (index * 16)
                    for index in range(limb_count))
        if value > 0xFFFFFF:
            raise ValueError(f"{path}: packed value exceeds 24 bits")
        values.append(value)
        offset = tag + 1
    if offset != len(words) - 1 or len(values) != expected_count:
        raise ValueError(f"{path}: decoded list length mismatch")
    return list(reversed(values)), {
        "file": str(path),
        "file_sha256": hashlib.sha256(raw).hexdigest(),
        "list_values": len(values),
        "checksum": f"0x{int.from_bytes(raw[-2:], 'big'):04x}",
        "tokenized_name": metadata.get("name", b"").hex(),
    }


def reconstruct(first: Path, second: Path, expected_fnv: int) -> tuple[bytes, dict]:
    a, first_report = decode_list(first, 100)
    b, second_report = decode_list(second, 82)
    packed = a + b
    raw = b"".join(value.to_bytes(3, "little") for value in packed)
    if len(raw) != 546 or raw[-2:] != b"\x00\x00":
        raise ValueError("unexpected final packed-byte padding")
    record = raw[:RECORD_BYTES]
    fnv = 2166136261
    for byte in record:
        fnv = ((fnv ^ byte) * 16777619) & 0xFFFFFFFF
    if fnv != expected_fnv:
        raise ValueError(f"hardware fingerprint mismatch: {fnv:#x} != {expected_fnv:#x}")
    if (record[:32] != EXPECTED_PREFIX or
            struct.unpack_from("<I", record, 500)[0] != 0x23455432 or
            record[504] != 0 or
            struct.unpack_from("<I", record, 512)[0] != 10 or
            struct.unpack_from("<I", record, 516)[0] != 500):
        raise ValueError("record header or read-only diagnostic prefix differs")
    report = {"record_bytes": len(record), "record_sha256": hashlib.sha256(record).hexdigest(),
              "fnv1a32": f"0x{fnv:08x}", "header_status": record[504],
              "header_type": 10, "data_bytes": 500,
              "first_list": first_report, "second_list": second_report}
    return record, report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first_list", type=Path)
    parser.add_argument("second_list", type=Path)
    parser.add_argument("--expected-fnv", type=lambda value: int(value, 0), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    record, report = reconstruct(args.first_list.resolve(), args.second_list.resolve(),
                                 args.expected_fnv)
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(record)
    output.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"output": str(output), **report}, indent=2))


if __name__ == "__main__":
    main()
