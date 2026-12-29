"""Build a read-only identity probe for the physical post-GC record header."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload


SOURCE = """/* Read only the expected relocated GCBOOT header. */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push {r4,lr}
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
    adr r4,result
    ldr r0,=0x00fc1914
    ldr r1,[r0]
    str r1,[r4],#4
    ldr r1,[r0,#4]
    str r1,[r4],#4
    ldr r1,[r0,#16]
    str r1,[r4],#4
    ldr r1,[r0,#28]
    str r1,[r4],#4
    ldr r1,[r0,#32]
    str r1,[r4],#4
    ldr r1,[r0,#36]
    str r1,[r4]
    movs r0,#85
    pop {r4,pc}
wrong_os:
    movs r0,#89
    pop {r4,pc}
.ltorg
.org 256
result:
    .space 24
"""


def build(output: Path) -> dict:
    scratch = ROOT / ".build/gc-fix-header14-build"
    scratch.mkdir(parents=True, exist_ok=True)
    source = scratch / "gc_fix_header14.S"
    source.write_text(SOURCE, encoding="utf-8")
    payload, _ = compile_payload(source, scratch / "native")
    if len(payload) != 280 or payload[256:] != bytes(24):
        raise RuntimeError("header probe result slot changed")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    old = "    print('NATIVE', entry())"
    new = ("    status = entry()\n"
           "    print('GCIDENT', status, hex(read32(payload, 256)), hex(read32(payload, 260)), hex(read32(payload, 264)))\n"
           "    print('GCNAME', hex(read32(payload, 268)), hex(read32(payload, 272)), hex(read32(payload, 276)))")
    if template.count(old) != 1:
        raise RuntimeError("loader result line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("# Read-only post-GC record identity.\n" +
                      template.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
                              .replace(old, new), encoding="utf-8")
    return {"program": str(output),
            "program_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "expected_lines": [
                "GCIDENT 42 0x23455432 0xff 0x1000",
                "GCNAME 0xe802e806 0xe80ee801 0xe813e80e",
            ],
            "scope": "read-only expected GCBOOT header identity"}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "deliver/GcFixHeader14.py")
    args = parser.parse_args()
    print(json.dumps(build(args.output.resolve()), indent=2))
