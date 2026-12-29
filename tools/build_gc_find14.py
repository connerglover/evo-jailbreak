"""Build a read-only scan for the active GCBOOT Archive header."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload


SOURCE = """/* Read-only bounded scan for the active GCBOOT header. */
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
    cmp r0,#255
    bne advance
    ldr r0,[r4,#28]
    ldr r1,=0xe802e806
    cmp r0,r1
    bne advance
    ldr r0,[r4,#32]
    ldr r1,=0xe80ee801
    cmp r0,r1
    bne advance
    ldr r0,[r4,#36]
    ldr r1,=0xe813e80e
    cmp r0,r1
    bne advance
    ldr r0,[r4,#40]
    cbnz r0,advance
    cmp r6,#0
    bne invalid
    mov r6,r4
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
    ldr r1,=0x00f00000
    cmp r4,r1
    blo invalid
    adds r5,#1
    b scan
complete:
    cbz r6,invalid
    adr r7,result
    str r5,[r7],#4
    str r6,[r7],#4
    ldr r0,[r6,#16]
    str r0,[r7],#4
    ldrb r0,[r6,#4]
    str r0,[r7],#4
    str r4,[r7]
    movs r0,#85
    pop {r4-r7,pc}
wrong_os:
    movs r0,#89
    pop {r4-r7,pc}
invalid:
    movs r0,#93
    pop {r4-r7,pc}
.ltorg
.org 320
result:
    .space 20
"""


def build(output: Path) -> dict:
    scratch = ROOT / ".build/gc-find14-build"
    scratch.mkdir(parents=True, exist_ok=True)
    source = scratch / "gc_find14.S"
    source.write_text(SOURCE, encoding="utf-8")
    payload, _ = compile_payload(source, scratch / "native")
    if len(payload) != 340 or payload[320:] != bytes(20):
        raise RuntimeError("GCBOOT scan result slot changed")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    old = "    print('NATIVE', entry())"
    new = ("    status = entry()\n"
           "    print('GCFIND', status, read32(payload, 320), read32(payload, 324), read32(payload, 328))\n"
           "    print('GCSTATE', read32(payload, 332), read32(payload, 336))")
    if template.count(old) != 1:
        raise RuntimeError("loader output line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("# Read-only search for active GCBOOT; no flash writes.\n" +
                      template.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
                              .replace(old, new), encoding="utf-8")
    return {"program": str(output),
            "program_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "emulator_expected_lines": [
                "GCFIND 42 14 16521492 4096",
                "GCSTATE 255 16517352",
            ],
            "scope": "read-only bounded Archive header scan"}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "deliver/GcFind14.py")
    args = parser.parse_args()
    print(json.dumps(build(args.output.resolve()), indent=2))
