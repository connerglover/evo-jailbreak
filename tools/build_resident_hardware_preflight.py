"""Build a read-only GCFIXB and 12 KiB Archive-space preflight."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload


SOURCE = """/* Read-only bounded scan for the active 4 KiB GCFIXB. */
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
    ldr r4,=0x00ffffd4
    movs r5,#0
    movs r6,#0
    adr r7,result
scan:
    cmp r5,#32
    bhs invalid
    ldr r0,[r4]
    ldr r1,=0xffffffff
    cmp r0,r1
    beq complete
    ldr r1,=0x23455432
    cmp r0,r1
    bne invalid
    ldrb r0,[r4,#4]
    cmp r0,#0
    beq advance
    cmp r0,#255
    bne invalid
    ldr r0,[r4,#40]
    cmp r0,#0
    bne advance
    ldr r0,[r4,#28]
    ldr r1,=0xe802e806  /* G,C */
    cmp r0,r1
    bne check_appimg
    ldr r0,[r4,#32]
    ldr r1,=0xe808e805  /* F,I */
    cmp r0,r1
    bne check_appimg
    ldr r0,[r4,#36]
    ldr r1,=0xe801e817  /* X,B */
    cmp r0,r1
    bne check_appimg
    ldr r0,[r4,#16]
    ldr r1,=4096
    cmp r0,r1
    bne invalid
    cmp r6,#0
    bne invalid
    mov r6,r4
    b advance
check_appimg:
    ldr r0,[r4,#28]
    ldr r1,=0xe80fe800
    cmp r0,r1
    bne check_evcapp
    ldr r0,[r4,#32]
    ldr r1,=0xe808e80f
    cmp r0,r1
    bne check_evcapp
    ldr r0,[r4,#36]
    ldr r1,=0xe806e80c
    cmp r0,r1
    bne check_evcapp
    ldr r0,[r7,#24]
    cmp r0,#0
    bne invalid
    str r4,[r7,#24]
    b advance
check_evcapp:
    ldr r0,[r4,#28]
    ldr r1,=0xe815e804
    cmp r0,r1
    bne check_icoapp
    ldr r0,[r4,#32]
    ldr r1,=0xe800e802
    cmp r0,r1
    bne check_icoapp
    ldr r0,[r4,#36]
    ldr r1,=0xe80fe80f
    cmp r0,r1
    bne check_icoapp
    ldr r0,[r7,#28]
    cmp r0,#0
    bne invalid
    str r4,[r7,#28]
    b advance
check_icoapp:
    ldr r0,[r4,#28]
    ldr r1,=0xe802e808
    cmp r0,r1
    bne advance
    ldr r0,[r4,#32]
    ldr r1,=0xe800e80e
    cmp r0,r1
    bne advance
    ldr r0,[r4,#36]
    ldr r1,=0xe80fe80f
    cmp r0,r1
    bne advance
    ldr r0,[r7,#32]
    cmp r0,#0
    bne invalid
    str r4,[r7,#32]
advance:
    ldr r0,[r4,#16]
    cmp r0,#0
    beq invalid
    ldr r1,=0x00020000
    cmp r0,r1
    bhi invalid
    adds r0,#3
    bic r0,r0,#3
    subs r4,r4,r0
    subs r4,#44
    ldr r1,=0x00680000
    cmp r4,r1
    blo invalid
    adds r5,#1
    b scan
complete:
    cmp r6,#0
    beq invalid
    ldr r0,[r7,#24]
    cmp r0,#0
    beq invalid
    ldr r0,[r7,#28]
    cmp r0,#0
    beq invalid
    ldr r0,[r7,#32]
    cmp r0,#0
    beq invalid
    ldr r0,=12288
    subs r0,r4,r0
    ldr r1,=0x00680000
    cmp r0,r1
    blo invalid
    ldr r1,=12332
    movs r3,#1
erased_loop:
    ldrb r2,[r0],#1
    cmp r2,#255
    bne occupied
    subs r1,#1
    bne erased_loop
    b fingerprint
occupied:
    movs r3,#0
fingerprint:
    ldr r0,=4096
    subs r0,r6,r0
    ldr r1,=4140
    ldr r2,=0x811c9dc5
    ldr r7,=0x01000193
hash_loop:
    ldrb r12,[r0],#1
    eors r2,r12
    muls r2,r7
    subs r1,#1
    bne hash_loop
    adr r7,result
    str r5,[r7],#4
    str r6,[r7],#4
    mov.w r0,#4096
    str r0,[r7],#4
    str r4,[r7],#4
    str r2,[r7],#4
    str r3,[r7]
    movs r0,#85
    pop {r4-r7,pc}
wrong_os:
    movs r0,#89
    pop {r4-r7,pc}
invalid:
    movs r0,#93
    pop {r4-r7,pc}
.ltorg
.org 640
result:
    .space 36
"""


def build(output: Path) -> dict:
    scratch = ROOT / ".build/resident-preflight-build"
    scratch.mkdir(parents=True, exist_ok=True)
    source = scratch / "resident_preflight.S"
    source.write_text(SOURCE, encoding="utf-8")
    payload, _ = compile_payload(source, scratch / "native")
    if len(payload) != 676 or payload[640:] != bytes(36):
        raise RuntimeError("resident preflight result slot changed")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    old = "    print('NATIVE', entry())"
    new = ("    status = entry()\n"
           "    print('GCHOOK', status, read32(payload, 640), read32(payload, 644), read32(payload, 648), hex(read32(payload, 656)))\n"
           "    print('GCSPACE', read32(payload, 652), read32(payload, 660))\n"
           "    print('GCAPPS', read32(payload, 664), read32(payload, 668), read32(payload, 672))")
    if template.count(old) != 1:
        raise RuntimeError("loader output line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("# Read-only GCFIXB layout and erased-space preflight.\n" +
                      template.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
                              .replace(old, new), encoding="utf-8")
    return {"program": str(output),
            "program_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "expected_fixture_lines": [
                "GCHOOK 42 16 16513212 4096 0x3b3f6da3",
                "GCSPACE 16509072 1",
                "GCAPPS 16531896 16530316 16526176"],
            "scope": "read-only bounded Archive scan; no flash writes"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "deliver/GCRES.py")
    args = parser.parse_args()
    print(json.dumps(build(args.output.resolve()), indent=2))
