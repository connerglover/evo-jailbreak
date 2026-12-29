"""Build a small read-only GCBOOT data/header fingerprint probe."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload
from build_segmented_app_installer import fnv1a
from probe_current_icon_gc import records


SOURCE = """/* Read only the relocated GCBOOT data and header. */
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
    ldr r6,=0x00fc0914
    movw r5,#4096
    adr r7,result
    bl fingerprint
    str r2,[r7],#4
    ldr r6,=0x00fc1914
    movs r5,#44
    bl fingerprint
    str r2,[r7]
    movs r0,#85
    pop {r4-r7,pc}
fingerprint:
    ldr r2,=0x811c9dc5
    ldr r3,=0x01000193
next_byte:
    ldrb r4,[r6],#1
    eor r2,r2,r4
    muls r2,r3
    subs r5,#1
    bne next_byte
    bx lr
wrong_os:
    movs r0,#89
    pop {r4-r7,pc}
.ltorg
.org 256
result:
    .space 8
"""


def build(output: Path) -> dict:
    scratch = ROOT / ".build/gc-fix-base14-build"
    scratch.mkdir(parents=True, exist_ok=True)
    source = scratch / "gc_fix_base14.S"
    source.write_text(SOURCE, encoding="utf-8")
    payload, _ = compile_payload(source, scratch / "native")
    if len(payload) != 264 or payload[256:] != bytes(8):
        raise RuntimeError("base probe result slot changed")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    old = "    print('NATIVE', entry())"
    new = ("    result = entry()\n"
           "    print('GCBASE', result, hex(read32(payload, 256)), hex(read32(payload, 260)))")
    if template.count(old) != 1:
        raise RuntimeError("loader result line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("# Read-only GCBOOT data/header fingerprints.\n" +
                      template.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
                              .replace(old, new), encoding="utf-8")
    fixture = (ROOT / ".build/post-gc-fixture-7qagsecs/working.flash").read_bytes()
    record = records(fixture)["GCBOOT"]
    data = fixture[16 + record["data"]:16 + record["header"]]
    header = fixture[16 + record["header"]:16 + record["header"] + 44]
    return {"program": str(output),
            "program_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "emulator_expected_line":
                f"GCBASE 42 0x{fnv1a(data):08x} 0x{fnv1a(header):08x}",
            "scope": "read-only post-GC record diagnostic; no flash write"}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "deliver/GcFixBase14.py")
    args = parser.parse_args()
    print(json.dumps(build(args.output.resolve()), indent=2))
