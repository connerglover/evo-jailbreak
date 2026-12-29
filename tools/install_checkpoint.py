"""Versioned append-only installer checkpoint record format.

This module only constructs and parses host bytes. It never writes flash.
"""

from __future__ import annotations

import re
import struct
import zlib

from archive_python_record import encode as encode_python_record


MAGIC = b"EVCKP1"
SOURCE_PATTERN = re.compile(
    rb"#EVCKP1 ([0-9a-f]{64}) ([0-9A-F]{2}) ([0-9A-F]{4}) ([0-9A-F]{8}) *\r\n\Z")


def checksum(manifest_sha256: bytes, next_stage: int, sequence: int) -> int:
    return zlib.crc32(MAGIC + manifest_sha256 +
                      struct.pack("<BH", next_stage, sequence)) & 0xFFFFFFFF


def source(manifest_sha256: bytes, next_stage: int, sequence: int) -> bytes:
    if len(manifest_sha256) != 32 or not 0 <= next_stage <= 255 or not 0 <= sequence <= 65535:
        raise ValueError("checkpoint fields are out of range")
    value = checksum(manifest_sha256, next_stage, sequence)
    line = (f"#EVCKP1 {manifest_sha256.hex()} {next_stage:02X} "
            f"{sequence:04X} {value:08X}").encode("ascii")
    pad = (-len(line) - 2) % 4
    return line + b" " * pad + b"\n"


def decode_source(raw: bytes) -> tuple[bytes, int, int]:
    match = SOURCE_PATTERN.fullmatch(raw)
    if match is None:
        raise ValueError("invalid checkpoint source format")
    digest = bytes.fromhex(match.group(1).decode("ascii"))
    stage = int(match.group(2), 16)
    sequence = int(match.group(3), 16)
    reported = int(match.group(4), 16)
    if checksum(digest, stage, sequence) != reported:
        raise ValueError("checkpoint checksum differs")
    return digest, stage, sequence


def record(name: str, manifest_sha256: bytes, next_stage: int,
           sequence: int) -> tuple[bytes, bytes]:
    return encode_python_record(name, source(manifest_sha256, next_stage, sequence))
