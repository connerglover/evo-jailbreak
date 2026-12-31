"""Host model for one compact, append-only Archive progress record.

The record stores a manifest digest in immutable bytes and one eight-byte
commit slot per stage. This is a format and recovery model, not a guest writer.
OS acceptance and GarbageCollect preservation still need emulator validation.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import struct
import zlib


NAME = "EVJOUR"
MAGIC = b"EVJRNL1\0"
DATA_BYTES = 1024
SLOTS_AT = 64
SLOT_BYTES = 8
MAX_STAGES = (DATA_BYTES - SLOTS_AT) // SLOT_BYTES
ERASED = b"\xff" * SLOT_BYTES


def _header(data_length: int) -> bytes:
    tokens = [0xE800 + ord(char) - ord("A") for char in NAME]
    return (struct.pack("<7I", 0x23455432, 255, 0, 17, data_length, 8,
                        len(NAME) * 2) +
            struct.pack("<8H", *(tokens + [0] * (8 - len(tokens)))))


def _token(digest: bytes, index: int) -> bytes:
    result = hashlib.sha256(MAGIC + digest + struct.pack("<I", index)).digest()[:8]
    if result[:4] == b"\xff" * 4 or result[4:] == b"\xff" * 4:
        raise ValueError("journal token collides with erased word")
    return result


def build_record(manifest_digest: bytes, stage_count: int) -> tuple[bytes, bytes]:
    if len(manifest_digest) != 32 or not 1 <= stage_count <= MAX_STAGES:
        raise ValueError("manifest digest or stage count differs")
    data = bytearray(b"\xff" * DATA_BYTES)
    data[:8] = MAGIC
    struct.pack_into("<II", data, 8, 1, stage_count)
    data[16:48] = manifest_digest
    struct.pack_into("<I", data, 48, zlib.crc32(data[:48]))
    data[52:SLOTS_AT] = b"\0" * (SLOTS_AT - 52)
    return bytes(data), _header(len(data))


@dataclass(frozen=True)
class Progress:
    completed: int
    pending: str


def read(data: bytes, header: bytes, manifest_digest: bytes,
         stage_count: int) -> Progress:
    blank, expected_header = build_record(manifest_digest, stage_count)
    if (header != expected_header or len(data) != DATA_BYTES or
            data[:SLOTS_AT] != blank[:SLOTS_AT] or
            data[SLOTS_AT + stage_count * SLOT_BYTES:] !=
            blank[SLOTS_AT + stage_count * SLOT_BYTES:]):
        raise ValueError("journal identity, prefix, or unused space differs")
    completed = 0
    for index in range(stage_count):
        at = SLOTS_AT + index * SLOT_BYTES
        observed = data[at:at + SLOT_BYTES]
        expected = _token(manifest_digest, index)
        if observed == expected:
            completed += 1
            continue
        tail = data[at + SLOT_BYTES:SLOTS_AT + stage_count * SLOT_BYTES]
        if any(tail[j:j + SLOT_BYTES] != ERASED
               for j in range(0, len(tail), SLOT_BYTES)):
            raise ValueError("journal slots are out of order")
        if observed == ERASED:
            return Progress(completed, "erased")
        words = (observed[:4], observed[4:])
        wanted = (expected[:4], expected[4:])
        if words[0] == b"\xff" * 4 and words[1] != b"\xff" * 4:
            raise ValueError("journal commit word precedes token word")
        if any((int.from_bytes(have, "little") & int.from_bytes(want, "little")) !=
               int.from_bytes(want, "little") for have, want in zip(words, wanted)):
            raise ValueError("journal contains incompatible programmed bits")
        return Progress(completed, "word-prefix")
    return Progress(completed, "done")


def commit(data: bytes, header: bytes, manifest_digest: bytes,
           stage_count: int, stage: int, *, words: int = 2) -> bytes:
    """Model one or both monotonic word writes; caller verifies stage output."""
    progress = read(data, header, manifest_digest, stage_count)
    if stage != progress.completed or not 1 <= words <= 2 or stage >= stage_count:
        raise ValueError("journal stage or write count differs")
    result = bytearray(data)
    at = SLOTS_AT + stage * SLOT_BYTES
    wanted = _token(manifest_digest, stage)
    for offset in range(0, words * 4, 4):
        have = int.from_bytes(result[at + offset:at + offset + 4], "little")
        target = int.from_bytes(wanted[offset:offset + 4], "little")
        if have & target != target:
            raise ValueError("journal write would require setting flash bits")
        result[at + offset:at + offset + 4] = target.to_bytes(4, "little")
    read(bytes(result), header, manifest_digest, stage_count)
    return bytes(result)
