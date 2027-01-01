"""Read and select installer checkpoints from a host-side Evo flash image.

This is a recovery oracle for emulator tests. It does not run on a calculator
or write flash.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import struct

from install_checkpoint import decode_source


ARCHIVE_TOP = 0x00FFFFD4
ARCHIVE_FLOOR = 0x00680000
FLASH_PREFIX = 16


@dataclass(frozen=True)
class ArchiveEntry:
    name: str
    header: int
    data: int
    length: int
    status: int
    type_id: int


@dataclass(frozen=True)
class Checkpoint:
    name: str
    header: int
    manifest_sha256: bytes
    next_stage: int
    sequence: int


def entries(flash: bytes) -> list[ArchiveEntry]:
    if len(flash) < FLASH_PREFIX + 0x1000000 or flash[:8] != b"EVOFLASH":
        raise ValueError("not an Evo flash image")
    cursor = ARCHIVE_TOP
    result = []
    # Every accepted record moves at least 48 bytes toward the floor. The
    # Archive address range, rather than an arbitrary record count, bounds the
    # scan so large installer carrier sets remain visible to host recovery.
    while cursor >= ARCHIVE_FLOOR:
        header = flash[FLASH_PREFIX + cursor:FLASH_PREFIX + cursor + 44]
        if header[:4] == b"\xff" * 4:
            return result
        if header[:4] != b"2TE#" or header[4] not in (0, 255):
            raise ValueError(f"invalid Archive header at {cursor:#x}")
        length = struct.unpack_from("<I", header, 16)[0]
        padded = (length + 3) & ~3
        if not 0 < length <= 0x980000 or padded + 44 > cursor - ARCHIVE_FLOOR:
            raise ValueError(f"invalid Archive length at {cursor:#x}")
        name_length = struct.unpack_from("<I", header, 24)[0]
        if name_length % 2 or not 2 <= name_length <= 16:
            raise ValueError(f"invalid Archive name field at {cursor:#x}")
        tokens = struct.unpack_from("<8H", header, 28)
        letters = []
        for token in tokens[:name_length // 2]:
            if token == 0 and all(value == 0 for value in tokens[len(letters):]):
                break
            if 0xE800 <= token <= 0xE819:
                letters.append(chr(ord("A") + token - 0xE800))
            elif 0xE401 <= token <= 0xE40A:
                letters.append(chr(ord("0") + token - 0xE401))
            else:
                letters = []
                break
        name = "".join(letters)
        result.append(ArchiveEntry(name, cursor, cursor - padded, length,
                                   header[4], struct.unpack_from("<I", header, 12)[0]))
        cursor -= padded + 44
    raise ValueError("Archive chain crossed its floor without an erased header")


def python_source(flash: bytes, entry: ArchiveEntry) -> bytes:
    if entry.type_id != 17 or entry.status != 255:
        raise ValueError("entry is not an active Python script")
    data = flash[FLASH_PREFIX + entry.data:FLASH_PREFIX + entry.data + entry.length]
    if len(data) != entry.length or len(data) < 30:
        raise ValueError("short Python record")
    if struct.unpack_from("<III", data) != (1, 0x1101, 0x113):
        raise ValueError("invalid Python record prefix")
    name_length = struct.unpack_from("<I", data, 16)[0]
    if name_length != len(entry.name) or not 1 <= name_length <= 8:
        raise ValueError("Python record name length differs")
    if data[20:20 + name_length] != entry.name.encode("ascii") or data[20 + name_length] != 0:
        raise ValueError("Python record name differs")
    source_tag = struct.unpack_from("<I", data, 21 + name_length)[0]
    if source_tag >> 24 != 2:
        raise ValueError("invalid Python source tag")
    source_length = source_tag & 0xFFFFFF
    source_start = 25 + name_length
    if (source_start + source_length + 1 != entry.length or
            data[-1] != 0 or
            struct.unpack_from("<I", data, 12)[0] != entry.length - 8):
        raise ValueError("invalid Python source length")
    return data[source_start:source_start + source_length]


def checkpoints(flash: bytes) -> list[Checkpoint]:
    result = []
    for entry in entries(flash):
        if entry.type_id != 17 or entry.status != 255:
            continue
        try:
            raw = python_source(flash, entry)
        except ValueError:
            if entry.name.startswith("EVCK"):
                raise
            continue
        if not entry.name.startswith("EVCK") and not raw.startswith(b"#EVCKP1 "):
            continue
        try:
            manifest, stage, sequence = decode_source(raw)
        except ValueError as exc:
            raise ValueError(f"invalid checkpoint {entry.name} at {entry.header:#x}") from exc
        result.append(Checkpoint(entry.name, entry.header,
                                 manifest, stage, sequence))
    return result


def select(flash: bytes, manifest_sha256: bytes) -> Checkpoint | None:
    candidates = checkpoints(flash)
    wrong_manifest = [item for item in candidates
                      if item.manifest_sha256 != manifest_sha256]
    if wrong_manifest:
        raise ValueError("checkpoint manifest differs")
    if not candidates:
        return None
    by_sequence = {}
    for item in candidates:
        if item.sequence in by_sequence:
            raise ValueError(f"duplicate checkpoint sequence {item.sequence}")
        by_sequence[item.sequence] = item
    return by_sequence[max(by_sequence)]


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("flash", type=Path)
    parser.add_argument("manifest_sha256")
    args = parser.parse_args()
    selected = select(args.flash.read_bytes(), bytes.fromhex(args.manifest_sha256))
    print(selected)
