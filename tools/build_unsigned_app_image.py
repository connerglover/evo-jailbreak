"""Build a small unsigned MCUboot-shaped Evo App image for Archive experiments.

The image contains a real launcher record and native callbacks. It has a
matching SHA-256 TLV but no signature TLV, so secure boot does not authorize it.
The image is intended for the guest Archive launcher experiment, not a firmware
update or hardware transfer.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct

from audit_launcher_registry import ROOT
from build import compile_payload


IMAGE_VMA = 0x00FFF828
HEADER_SIZE = 0x40
BODY_SIZE = 0x400
RECORD_OFFSET = HEADER_SIZE
STUB_OFFSET = 0x7C
CALLBACK_OFFSET = 0x80
APP_ID = 0xB9
NAME = b"EvoApp\0"
PROTECTED_TLV = struct.pack("<HHHHI", 0x6908, 12, 0x50, 4, 0xFFFFFFFF)


def build_image(source: Path, scratch: Path, image_vma: int = IMAGE_VMA) -> tuple[bytes, dict]:
    callback, disassembly = compile_payload(source, scratch)
    name_offset = (CALLBACK_OFFSET + len(callback) + 3) & ~3
    if name_offset + len(NAME) > HEADER_SIZE + BODY_SIZE:
        raise ValueError("native App callback and name exceed image body")
    image = bytearray(b"\xff" * (HEADER_SIZE + BODY_SIZE))
    struct.pack_into("<IIHHIIII", image, 0,
                     0x96F3B83D, 0, HEADER_SIZE, len(PROTECTED_TLV),
                     BODY_SIZE, 0, 0x107, 0x1145)
    struct.pack_into("<5I", image, RECORD_OFFSET,
                     APP_ID, image_vma + name_offset,
                     image_vma + STUB_OFFSET + 1,
                     image_vma + CALLBACK_OFFSET + 1,
                     image_vma + STUB_OFFSET + 1)
    image[STUB_OFFSET:STUB_OFFSET + 4] = bytes.fromhex("00207047")  # movs r0,#0; bx lr
    image[CALLBACK_OFFSET:CALLBACK_OFFSET + len(callback)] = callback
    image[name_offset:name_offset + len(NAME)] = NAME
    image += PROTECTED_TLV
    digest = hashlib.sha256(image).digest()
    image += struct.pack("<HHHH", 0x6907, 40, 0x10, 32) + digest
    regular_at = HEADER_SIZE + BODY_SIZE + len(PROTECTED_TLV)
    if (len(image) != regular_at + 40 or
            struct.unpack_from("<HHI", image, 8) != (HEADER_SIZE, len(PROTECTED_TLV), BODY_SIZE) or
            struct.unpack_from("<5I", image, RECORD_OFFSET) !=
            (APP_ID, image_vma + name_offset, image_vma + STUB_OFFSET + 1,
             image_vma + CALLBACK_OFFSET + 1, image_vma + STUB_OFFSET + 1) or
            image[name_offset:name_offset + len(NAME)] != NAME or
            struct.unpack_from("<HHHH", image, regular_at) != (0x6907, 40, 0x10, 32) or
            hashlib.sha256(image[:regular_at]).digest() != image[regular_at + 8:]):
        raise RuntimeError("unsigned App image structure or digest mismatch")
    manifest = {
        "image_vma": f"0x{image_vma:08x}",
        "record_vma": f"0x{image_vma + RECORD_OFFSET:08x}",
        "callback_vma": f"0x{image_vma + CALLBACK_OFFSET + 1:08x}",
        "app_id": f"0x{APP_ID:02x}",
        "name": NAME[:-1].decode("ascii"),
        "header_size": HEADER_SIZE,
        "body_size": BODY_SIZE,
        "image_bytes": len(image),
        "sha256_tlv": digest.hex(),
        "signature_tlv_present": False,
        "secure_boot_checked": False,
    }
    (scratch / "callback-disassembly.txt").write_text(disassembly, encoding="utf-8")
    return bytes(image), manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "payload/unsigned_app.c")
    parser.add_argument("--output", type=Path, default=ROOT / ".build/unsigned-app-image.bin")
    parser.add_argument("--image-vma", type=lambda s: int(s, 0), default=IMAGE_VMA)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    image, manifest = build_image(args.source.resolve(), args.output.parent / "app-build",
                                  args.image_vma)
    args.output.write_bytes(image)
    (args.output.parent / "unsigned-app-image.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
