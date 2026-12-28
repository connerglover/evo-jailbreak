"""Relocate the supplied OS 7.1.0.4421 SmartPad App into an unsigned Archive image.

This is a pinned-firmware experiment, not a general Thumb linker or an OS App
installer. It copies the locally supplied SmartPad code, rebases its direct OS
branches and internal pointers, and omits the signature TLV. Emulator only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import zipfile

from audit_launcher_registry import ROOT, audit


OLD_VMA = 0x00674350
PACKAGE_TO_VMA = 0x280000
HEADER_SIZE = 0x40
BODY_SIZE = 0x3F0
PROTECTED_SIZE = 0x0C
APP_ID = 0xB9
EXTERNAL_CALLS = (
    (0x674770, 0x4BE050), (0x674464, 0x45495C),
    (0x6743FE, 0x4BE050), (0x6744A8, 0x44DA0C),
    (0x6744DC, 0x454A34), (0x6744E2, 0x44D768),
    (0x6744B4, 0x456D98), (0x6744F0, 0x44E600),
    (0x6744BC, 0x44CE14), (0x6744F6, 0x451D30),
    (0x6744C6, 0x452DEC), (0x6744CC, 0x44E40C),
    (0x674516, 0x44C918), (0x674524, 0x44D768),
    (0x674528, 0x451A44), (0x67454A, 0x44C918),
    (0x67454E, 0x451A44), (0x67456E, 0x4AD946),
    (0x674594, 0x44C628), (0x67459E, 0x44C628),
    (0x6745AA, 0x453C30), (0x6745B8, 0x44CFDC),
    (0x6745C0, 0x44D768), (0x6745C4, 0x451A44),
    (0x6745CA, 0x451A44), (0x6745E0, 0x454168),
    (0x6745F0, 0x44D768), (0x674602, 0x44C628),
    (0x674608, 0x451A44), (0x674622, 0x44D768),
    (0x67462C, 0x44C628), (0x674632, 0x451A44),
    (0x674642, 0x4991D4), (0x6746F8, 0x44DAE0),
    (0x6746DA, 0x44DAE0), (0x67471C, 0x44EFB4),
    (0x6746E2, 0x4511A4), (0x6746E8, 0x44E40C),
    (0x6746F2, 0x44EFB4),
)
EXTERNAL_JUMPS = ((0x6743B0, 0x454168), (0x674762, 0x44DA0C))
INTERNAL_POINTER_OFFSETS = (0x48, 0x4C, 0x50, 0x404)


def encode_branch(address: int, target: int, *, link: bool) -> bytes:
    delta = target - address - 4
    if delta & 1 or not -(1 << 24) <= delta < (1 << 24):
        raise ValueError(f"Thumb branch out of range: {address:#x} -> {target:#x}")
    imm = (delta >> 1) & 0xFFFFFF
    sign, i1, i2 = (imm >> 23) & 1, (imm >> 22) & 1, (imm >> 21) & 1
    j1, j2 = 1 - (i1 ^ sign), 1 - (i2 ^ sign)
    return struct.pack("<HH", 0xF000 | sign << 10 | (imm >> 11) & 1023,
                       (0xD000 if link else 0x9000) | j1 << 13 | j2 << 11 | imm & 2047)


def build_image(bundle: Path, image_vma: int, *, app_id: int = APP_ID) -> tuple[bytes, dict]:
    if not 0 <= app_id <= 255:
        raise ValueError("SmartPad App ID must fit one byte")
    audit(bundle)
    with zipfile.ZipFile(bundle) as archive:
        package = archive.read("TI84Evo_Package.84pk2")
    regular = HEADER_SIZE + BODY_SIZE + PROTECTED_SIZE
    offset = OLD_VMA - PACKAGE_TO_VMA
    signed = package[offset:offset + regular + 0x1D0]
    if (len(signed) != 1548 or
            struct.unpack_from("<IIHHIIII", signed) !=
            (0x96F3B83D, 0, HEADER_SIZE, PROTECTED_SIZE, BODY_SIZE, 0, 0x107, 0x1145) or
            struct.unpack_from("<5I", signed, HEADER_SIZE) !=
            (0xB8, 0x005C64BA, 0x006743D1, 0x006743DD, 0x00674485) or
            struct.unpack_from("<HHHH", signed, regular) !=
            (0x6907, 0x1D0, 0x10, 32) or
            struct.unpack_from("<HH", signed, regular + 40) != (1, 32) or
            struct.unpack_from("<HH", signed, regular + 76) != (0x23, 384)):
        raise ValueError("unexpected stock SmartPad image layout")
    if hashlib.sha256(signed[:regular]).digest() != signed[regular + 8:regular + 40]:
        raise ValueError("stock SmartPad digest mismatch")
    image = bytearray(signed[:regular + 40])
    struct.pack_into("<I", image, HEADER_SIZE, app_id)
    struct.pack_into("<H", image, regular + 2, 40)
    for address, target, link in (
            *((a, t, True) for a, t in EXTERNAL_CALLS),
            *((a, t, False) for a, t in EXTERNAL_JUMPS)):
        at = address - OLD_VMA
        if image[at:at + 4] != encode_branch(address, target, link=link):
            raise ValueError(f"stock SmartPad branch changed at {address:#x}")
        image[at:at + 4] = encode_branch(image_vma + at, target, link=link)
    found = []
    for at in range(0, HEADER_SIZE + BODY_SIZE - 3, 4):
        value = struct.unpack_from("<I", image, at)[0]
        if OLD_VMA <= value & ~1 < OLD_VMA + HEADER_SIZE + BODY_SIZE:
            struct.pack_into("<I", image, at, value + image_vma - OLD_VMA)
            found.append(at)
    if tuple(found) != INTERNAL_POINTER_OFFSETS:
        raise ValueError(f"internal SmartPad pointer layout changed: {found}")
    image[regular + 8:regular + 40] = hashlib.sha256(image[:regular]).digest()
    if struct.unpack_from("<5I", image, HEADER_SIZE) != (
            app_id, 0x005C64BA, image_vma + 0x81,
            image_vma + 0x8D, image_vma + 0x135):
        raise ValueError("relocated SmartPad launcher record mismatch")
    manifest = {
        "image_vma": f"0x{image_vma:08x}",
        "record_vma": f"0x{image_vma + HEADER_SIZE:08x}",
        "callback_vma": f"0x{image_vma + 0x8D:08x}",
        "source_stock_app": "SmartPad",
        "app_id": f"0x{app_id:02x}",
        "image_bytes": len(image),
        "external_calls_rebased": len(EXTERNAL_CALLS),
        "external_jumps_rebased": len(EXTERNAL_JUMPS),
        "internal_pointers_rebased": len(found),
        "sha256_tlv": image[regular + 8:regular + 40].hex(),
        "signature_tlv_present": False,
        "secure_boot_checked": False,
    }
    return bytes(image), manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--image-vma", type=lambda value: int(value, 0), default=0x00FFFA54)
    parser.add_argument("--output", type=Path, default=ROOT / ".build/relocated-smartpad-unsigned.bin")
    args = parser.parse_args()
    image, manifest = build_image(args.bundle.resolve(), args.image_vma)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(image)
    args.output.with_suffix(".json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
