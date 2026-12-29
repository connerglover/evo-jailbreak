"""Build a read-only six-header fingerprint probe for the GC migration."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload
from build_gc_upgrade16 import REQUIRED_HEADERS


SOURCE = """/* Read six installed Archive headers; write only the RAM result. */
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
    adr r4,headers
    adr r5,result
    movs r6,#6
next_header:
    ldr r0,[r4],#4
    movs r1,#44
    ldr r2,=0x811c9dc5
    ldr r3,=0x01000193
next_byte:
    ldrb r7,[r0],#1
    eor r2,r2,r7
    muls r2,r3
    subs r1,#1
    bne next_byte
    str r2,[r5],#4
    subs r6,#1
    bne next_header
    movs r0,#85
    pop {r4-r7,pc}
wrong_os:
    movs r0,#89
    pop {r4-r7,pc}
.ltorg
.align 2
headers:
@HEADERS@
.org 256
result:
    .space 24
"""


def build(output: Path) -> dict:
    scratch = ROOT / ".build/gc-preflight16-build"
    scratch.mkdir(parents=True, exist_ok=True)
    source = scratch / "gc_preflight16.S"
    source.write_text(SOURCE.replace(
        "@HEADERS@", "\n".join(f"    .word 0x{address:08x}"
                               for address, _ in REQUIRED_HEADERS)),
        encoding="utf-8")
    payload, _ = compile_payload(source, scratch / "native")
    if len(payload) != 280 or payload[256:] != bytes(24):
        raise RuntimeError("GC preflight RAM result slot changed")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    old = "    print('NATIVE', entry())"
    expected = tuple(value for _, value in REQUIRED_HEADERS)
    new = ("    result = entry()\n"
           "    actual = tuple(read32(payload, 256 + 4 * index) for index in range(6))\n"
           f"    expected = {expected!r}\n"
           "    print('GCHEAD', result, 'OK' if actual == expected else 'MISMATCH')\n"
           "    print('H0', *(hex(value) for value in actual[:3]))\n"
           "    print('H1', *(hex(value) for value in actual[3:]))")
    if template.count(old) != 1:
        raise RuntimeError("loader output line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("# Read-only six-header GC migration preflight.\n" +
                      template.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
                              .replace(old, new), encoding="utf-8")
    return {"program": str(output),
            "program_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "native_bytes": len(payload),
            "expected": [f"0x{value:08x}" for value in expected],
            "scope": "read-only; emulator validation required before hardware"}


if __name__ == "__main__":
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "deliver/GcPreflight16.py")
    args = parser.parse_args()
    print(json.dumps(build(args.output.resolve()), indent=2))
