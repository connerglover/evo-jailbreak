"""Build a read-only fingerprint probe for the post-GC old GCBOOT record."""

from __future__ import annotations

import hashlib
from pathlib import Path

from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload


SOURCE = """/* Read only the relocated GCBOOT record and RAM result slot. */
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
    ldr r0,=0x00fc0914
    ldr r1,=4140
    ldr r2,=0x811c9dc5
    ldr r3,=0x01000193
fingerprint_next:
    ldrb r4,[r0],#1
    eor r2,r2,r4
    muls r2,r3
    subs r1,#1
    bne fingerprint_next
    adr r0,result
    str r2,[r0]
    movs r0,#85
    pop {r4-r7,pc}
wrong_os:
    movs r0,#89
    pop {r4-r7,pc}
.ltorg
.org 256
result:
    .word 0
"""


def build(output: Path, *, record_data: int = 0x00FC0914,
          expected_fnv: int = 0xBC55A030,
          label: str = "GCOLD") -> dict:
    scratch = ROOT / ".build/gc-fix-probe14-build"
    scratch.mkdir(parents=True, exist_ok=True)
    source = scratch / "gc_fix_probe14.S"
    source.write_text(SOURCE.replace("0x00fc0914", f"0x{record_data:08x}"),
                      encoding="utf-8")
    payload, _ = compile_payload(source, scratch / "native")
    if len(payload) != 260 or payload[256:] != bytes(4):
        raise RuntimeError("read-only probe result slot changed")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    old = "    print('NATIVE', entry())"
    new = ("    status = entry()\n"
           f"    print({label!r}, status, hex(read32(payload, 256)))")
    if template.count(old) != 1:
        raise RuntimeError("loader result line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("# Read-only post-GC GCBOOT record fingerprint.\n" +
                      template.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
                              .replace(old, new), encoding="utf-8")
    return {"program": str(output),
            "program_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "expected_line": f"{label} 42 0x{expected_fnv:08x}",
            "scope": "read-only fingerprint of the old 4140-byte record"}


if __name__ == "__main__":
    import argparse
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "deliver/GcFixRecord14.py")
    args = parser.parse_args()
    print(json.dumps(build(args.output.resolve()), indent=2))
