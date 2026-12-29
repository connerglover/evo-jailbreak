"""Build a read-only header map probe for the physical post-GC Archive order."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct

from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload
from build_segmented_app_installer import fnv1a


ADDRESSES = (0x00FC41B8, 0x00FC3B8C, 0x00FC2B60, 0x00FC1B34, 0x00FC0B08)


SOURCE = """/* Read only five Archive headers in the reordered layout. */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push {r4-r7,lr}
    ldr r0,=0x00382504
    ldr r1,[r0]
    ldr r2,=0xf0002500
    cmp r1,r2
    bne wrong_os
    ldr r0,=0x00384a5c
    ldr r1,[r0]
    ldr r2,=0xb08db5f0
    cmp r1,r2
    bne wrong_os
    adr r6,addresses
    adr r7,result
    movs r5,#5
next_header:
    ldr r0,[r6],#4
    movs r1,#44
    ldr r2,=0x811c9dc5
    ldr r3,=0x01000193
next_byte:
    ldrb r4,[r0],#1
    eor r2,r2,r4
    muls r2,r3
    subs r1,#1
    bne next_byte
    str r2,[r7],#4
    subs r5,#1
    bne next_header
    ldr r0,=0x00fc0b08
    ldr r1,[r0,#16]
    str r1,[r7],#4
    ldrb r1,[r0,#4]
    str r1,[r7],#4
    ldr r1,[r0,#28]
    str r1,[r7]
    movs r0,#85
    pop {r4-r7,pc}
wrong_os:
    movs r0,#89
    pop {r4-r7,pc}
.balign 4
addresses:
    .word 0x00fc41b8,0x00fc3b8c,0x00fc2b60,0x00fc1b34,0x00fc0b08
.ltorg
.org 320
result:
    .space 32
"""


def build(output: Path) -> dict:
    scratch = ROOT / ".build/gc-map14-build"
    scratch.mkdir(parents=True, exist_ok=True)
    source = scratch / "gc_map14.S"
    source.write_text(SOURCE, encoding="utf-8")
    payload, _ = compile_payload(source, scratch / "native")
    if len(payload) != 352 or payload[320:] != bytes(32):
        raise RuntimeError("GC map result slot changed")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    old = "    print('NATIVE', entry())"
    new = ("    status = entry()\n"
           "    print('MAPA', status, hex(read32(payload, 320)), hex(read32(payload, 324)), hex(read32(payload, 328)))\n"
           "    print('MAPB', hex(read32(payload, 332)), hex(read32(payload, 336)))\n"
           "    print('LOW', read32(payload, 340), read32(payload, 344), hex(read32(payload, 348)))")
    if template.count(old) != 1:
        raise RuntimeError("loader output line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("# Read-only five-header post-GC map; no flash writes.\n" +
                      template.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
                              .replace(old, new), encoding="utf-8")
    image = (ROOT / ".build/post-gc-order-hypothesis/working.flash").read_bytes()
    hashes = [fnv1a(image[16 + address:16 + address + 44]) for address in ADDRESSES]
    bottom_name = struct.unpack_from("<I", image, 16 + ADDRESSES[-1] + 28)[0]
    return {"program": str(output),
            "program_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "hypothesis_expected_lines": [
                "MAPA 42 " + " ".join(hex(value) for value in hashes[:3]),
                "MAPB " + " ".join(hex(value) for value in hashes[3:]),
                f"LOW 500 255 0x{bottom_name:x}",
            ],
            "scope": "read-only post-GC header positions and bottom record identity"}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "deliver/GcMap14.py")
    args = parser.parse_args()
    print(json.dumps(build(args.output.resolve()), indent=2))
