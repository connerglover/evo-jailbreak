"""Experimental relocation of pinned stock EasyData into unsigned Archive.

This follows direct Thumb control flow from in-image pointers and known table
branches, rebases OS calls and image pointers, and drops the signature TLV.
Unresolved indirect dispatch means the result must be tested in the emulator
before it is considered for a physical calculator.
"""

from __future__ import annotations

import argparse
from collections import Counter, deque
import hashlib
import json
from pathlib import Path
import struct
import zipfile

from capstone import Cs, CS_ARCH_ARM, CS_GRP_CALL, CS_GRP_JUMP, CS_MODE_THUMB
from capstone.arm import ARM_OP_IMM

from audit_launcher_registry import ROOT, audit
from relocate_stock_smartpad import encode_branch


OLD_VMA = 0x006278A0
PACKAGE_TO_VMA = 0x280000
HEADER_SIZE = 0x40
BODY_SIZE = 97548
PROTECTED_SIZE = 12
APP_ID = 0xB9
EXPECTED_POINTERS = 77
TABLE_COUNTS = {
    0x62FF62: 6, 0x62CB92: 8, 0x62CB1C: 6, 0x63B686: 8,
    0x63033A: 10, 0x629050: 4, 0x628EB6: 4, 0x629E54: 12,
    0x62D0E0: 8, 0x62D5A8: 35, 0x62D132: 8, 0x6361FC: 4,
    0x63885E: 20, 0x6388A2: 7,
    # 0x637ca8 bounds the first index to 0..3; 0x63982c bounds the second
    # to 0..5 before either TBB instruction is reached.
    0x637CEA: 4, 0x63983E: 6,
}


def direct_external_edges(data: bytes) -> tuple[list[tuple[int, str, int]], dict]:
    end = OLD_VMA + HEADER_SIZE + BODY_SIZE
    pointers = [(at, struct.unpack_from("<I", data, at)[0])
                for at in range(0, HEADER_SIZE + BODY_SIZE - 3, 4)
                if OLD_VMA <= (struct.unpack_from("<I", data, at)[0] & ~1) < end]
    if len(pointers) != EXPECTED_POINTERS:
        raise ValueError(f"EasyData in-image pointer count changed: {len(pointers)}")
    disassembler = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    disassembler.detail = True
    todo = deque(value & ~1 for _, value in pointers if value & 1)
    seen = set()
    external = {}
    unresolved = set()
    table_seen = set()
    while todo:
        pc = todo.pop()
        if not OLD_VMA <= pc < end or pc in seen:
            continue
        seen.add(pc)
        decoded = list(disassembler.disasm(data[pc - OLD_VMA:pc - OLD_VMA + 4],
                                            pc, count=1))
        if not decoded:
            continue
        instruction = decoded[0]
        next_pc = pc + instruction.size
        if instruction.mnemonic in ("tbb", "tbh"):
            count = TABLE_COUNTS.get(pc)
            if count is None:
                unresolved.add(pc)
            else:
                table_seen.add(pc)
                unit = 1 if instruction.mnemonic == "tbb" else 2
                for index in range(count):
                    at = pc + 4 - OLD_VMA + index * unit
                    offset = (data[at] if unit == 1 else
                              struct.unpack_from("<H", data, at)[0])
                    target = pc + 4 + 2 * offset
                    if not OLD_VMA <= target < end:
                        raise ValueError(f"EasyData table target outside image: {pc:#x}")
                    todo.append(target)
            continue
        if instruction.group(CS_GRP_JUMP) or instruction.group(CS_GRP_CALL):
            target = next((op.imm for op in instruction.operands
                           if op.type == ARM_OP_IMM), None)
            if target is not None and (instruction.mnemonic.startswith("b") or
                                       instruction.mnemonic in ("cbz", "cbnz")):
                target &= ~1
                if OLD_VMA <= target < end:
                    todo.append(target)
                elif instruction.mnemonic in ("bl", "b.w"):
                    if not 0x00380000 <= target < 0x00613000:
                        raise ValueError(f"unexpected EasyData branch target: {pc:#x} -> {target:#x}")
                    external[pc] = (instruction.mnemonic, target)
                else:
                    raise ValueError(f"unexpected branch out of EasyData: {pc:#x}")
            elif instruction.mnemonic not in ("bx", "blx"):
                unresolved.add(pc)
            if instruction.mnemonic in ("b", "b.w", "bx", "bxj"):
                continue
        if instruction.mnemonic == "pop" and "pc" in instruction.op_str:
            continue
        if instruction.mnemonic in ("udf", "bkpt"):
            continue
        if next_pc < end:
            todo.append(next_pc)
    return [(address, *edge) for address, edge in sorted(external.items())], {
        "reachable_instructions": len(seen),
        "in_image_pointer_words": len(pointers),
        "table_branches_followed": len(table_seen),
        "unresolved_indirect_branches": [f"0x{pc:08x}" for pc in sorted(unresolved)],
        "external_direct_branch_types": dict(Counter(edge[0] for edge in external.values())),
    }


def build_image(bundle: Path, image_vma: int) -> tuple[bytes, dict]:
    audit(bundle)
    with zipfile.ZipFile(bundle) as archive:
        package = archive.read("TI84Evo_Package.84pk2")
    regular_at = HEADER_SIZE + BODY_SIZE + PROTECTED_SIZE
    offset = OLD_VMA - PACKAGE_TO_VMA
    signed = package[offset:offset + regular_at + 464]
    if (len(signed) != regular_at + 464 or
            struct.unpack_from("<IIHHIIII", signed) !=
            (0x96F3B83D, 0, HEADER_SIZE, PROTECTED_SIZE, BODY_SIZE,
             0, 0x107, 0x1145) or
            struct.unpack_from("<5I", signed, HEADER_SIZE) !=
            (0xB2, 0x005C6493, 0x00638775, 0x006387D9, 0x00638A21) or
            struct.unpack_from("<HHHH", signed, regular_at) !=
            (0x6907, 464, 0x10, 32) or
            struct.unpack_from("<HH", signed, regular_at + 76) != (0x23, 384) or
            hashlib.sha256(signed[:regular_at]).digest() !=
            signed[regular_at + 8:regular_at + 40]):
        raise ValueError("stock EasyData image layout or digest changed")
    edges, inventory = direct_external_edges(signed)
    image = bytearray(signed[:regular_at + 40])
    struct.pack_into("<I", image, HEADER_SIZE, APP_ID)
    struct.pack_into("<H", image, regular_at + 2, 40)
    delta = image_vma - OLD_VMA
    pointer_offsets = []
    for at in range(0, HEADER_SIZE + BODY_SIZE - 3, 4):
        value = struct.unpack_from("<I", image, at)[0]
        if OLD_VMA <= (value & ~1) < OLD_VMA + HEADER_SIZE + BODY_SIZE:
            struct.pack_into("<I", image, at, value + delta)
            pointer_offsets.append(at)
    if len(pointer_offsets) != EXPECTED_POINTERS:
        raise ValueError("EasyData pointer relocation count changed")
    for address, mnemonic, target in edges:
        at = address - OLD_VMA
        link = mnemonic == "bl"
        expected = encode_branch(address, target, link=link)
        if image[at:at + 4] != expected:
            raise ValueError(f"EasyData branch changed or overlapped pointer: {address:#x}")
        image[at:at + 4] = encode_branch(image_vma + at, target, link=link)
    image[regular_at + 8:regular_at + 40] = hashlib.sha256(image[:regular_at]).digest()
    record = struct.unpack_from("<5I", image, HEADER_SIZE)
    if (record != (APP_ID, 0x005C6493, image_vma + 0x10ED5,
                   image_vma + 0x10F39, image_vma + 0x11181) or
            hashlib.sha256(image[:regular_at]).digest() != image[regular_at + 8:] or
            len(image) != 97664):
        raise RuntimeError("relocated EasyData record or SHA-256 TLV mismatch")
    manifest = {"source_stock_app": "EasyData", "source_image_vma": f"0x{OLD_VMA:08x}",
                "image_vma": f"0x{image_vma:08x}",
                "record_vma": f"0x{image_vma + HEADER_SIZE:08x}",
                "callback_vma": f"0x{record[3]:08x}",
                "image_bytes": len(image), "body_size": BODY_SIZE,
                "app_id": f"0x{APP_ID:02x}", "sha256_tlv": image[regular_at + 8:].hex(),
                "signature_tlv_present": False,
                "external_direct_branches_rebased": len(edges),
                "internal_pointers_rebased": len(pointer_offsets),
                **inventory,
                "scope": "experimental static relocation; emulator execution required"}
    return bytes(image), manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path,
                        default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--image-vma", type=lambda value: int(value, 0), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    image, manifest = build_image(args.bundle.resolve(), args.image_vma)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(image)
    args.output.with_suffix(".json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
