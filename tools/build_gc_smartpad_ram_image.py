"""Build the unsigned SmartPad RAM copy with nearby veneers for OS calls.

The stock-image bytes come from the local pinned OS bundle. This image is
copied from GCBOOT into RAM at boot, so Archive compaction cannot move its
instructions or launcher pointers during a live session.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
import struct

from audit_launcher_registry import ROOT
from relocate_stock_smartpad import (EXTERNAL_CALLS, EXTERNAL_JUMPS,
                                     INTERNAL_POINTER_OFFSETS, OLD_VMA,
                                     encode_branch, build_image)


RAM_VMA = 0x20150000
ARCHIVE_IMAGE_VMA = 0x00FC3A18
CAPACITY = 1536


def build(bundle: Path) -> tuple[bytes, dict]:
    archived, original = build_image(bundle, ARCHIVE_IMAGE_VMA)
    image = bytearray(archived)
    veneer_base = (len(image) + 3) & ~3
    targets = ((*((address, target, True) for address, target in EXTERNAL_CALLS),
                *((address, target, False) for address, target in EXTERNAL_JUMPS)))
    for index, (address, target, link) in enumerate(targets):
        at = address - OLD_VMA
        if image[at:at + 4] != encode_branch(ARCHIVE_IMAGE_VMA + at,
                                             target, link=link):
            raise RuntimeError("archived SmartPad branch differs from pinned OS")
        veneer = RAM_VMA + veneer_base + index * 8
        image[at:at + 4] = encode_branch(RAM_VMA + at, veneer, link=link)
    delta = RAM_VMA - ARCHIVE_IMAGE_VMA
    for at in INTERNAL_POINTER_OFFSETS:
        pointer = struct.unpack_from("<I", image, at)[0]
        if not ARCHIVE_IMAGE_VMA <= pointer & ~1 < ARCHIVE_IMAGE_VMA + len(archived):
            raise RuntimeError("unexpected internal SmartPad pointer")
        struct.pack_into("<I", image, at, pointer + delta)
    regular = 0x40 + 0x3F0 + 0x0C
    image[regular + 8:regular + 40] = hashlib.sha256(image[:regular]).digest()
    image.extend(b"\xff" * (veneer_base - len(image)))
    for _, target, _ in targets:
        image.extend(struct.pack("<HHI", 0xF8DF, 0xF000, target | 1))
    if len(image) > CAPACITY:
        raise RuntimeError("SmartPad RAM image exceeds reserved GCBOOT slot")
    image.extend(b"\xff" * (CAPACITY - len(image)))
    record = struct.unpack_from("<5I", image, 0x40)
    if record != (0xB9, 0x005C64BA, RAM_VMA + 0x81,
                  RAM_VMA + 0x8D, RAM_VMA + 0x135):
        raise RuntimeError("SmartPad launcher was not rebased into RAM")
    manifest = {"ram_vma": f"0x{RAM_VMA:08x}",
                "bytes": len(image), "veneer_count": len(targets),
                "source_archive_vma": f"0x{ARCHIVE_IMAGE_VMA:08x}",
                "sha256": hashlib.sha256(image).hexdigest(),
                "source_sha256": original["sha256_tlv"],
                "scope": "pinned-OS emulator prototype"}
    return bytes(image), manifest


if __name__ == "__main__":
    import json
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    image, manifest = build(bundle)
    out = ROOT / ".build/gc-smartpad-ram-image.bin"
    out.write_bytes(image)
    print(json.dumps(manifest, indent=2))
