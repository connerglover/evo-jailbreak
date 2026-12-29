"""Build a small read-only check of the first physical-order GCFIXA block."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload
from build_gc_boot_record import build as build_record
from build_segmented_app_installer import fnv1a


SOURCE = """/* Read-only PF0 block and old GCBOOT status check. */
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
    ldr r0,=0x00fbf8e8
    ldr r1,=1024
    ldr r2,=0x811c9dc5
    ldr r3,=0x01000193
hash_next:
    ldrb r4,[r0],#1
    eor r2,r2,r4
    muls r2,r3
    subs r1,#1
    bne hash_next
    adr r0,result
    str r2,[r0]
    ldr r1,=0x00fc1b38
    ldrb r2,[r1]
    str r2,[r0,#4]
    movs r0,#85
    pop {r4,pc}
wrong_os:
    movs r0,#89
    pop {r4,pc}
.ltorg
.org 256
result:
    .space 8
"""


def build(output: Path, *, index: int = 0, label: str = "PFZERO") -> dict:
    if index not in range(4):
        raise ValueError("GCFIXA data has four 1,024-byte blocks")
    scratch = ROOT / ".build/pf0-status14-build"
    scratch.mkdir(parents=True, exist_ok=True)
    data, _, _ = build_record(scratch / "record", runner=True)
    record = bytearray(data)
    record[20:28] = b"GCFIXA\0\0"
    expected = fnv1a(record[index * 1024:(index + 1) * 1024])
    erased = fnv1a(b"\xff" * 1024)
    source = scratch / "pf0_status.S"
    source.write_text(SOURCE.replace("0x00fbf8e8",
                                     f"0x{0x00FBF8E8 + 1024 * index:08x}"),
                      encoding="utf-8")
    payload, _ = compile_payload(source, scratch / "native")
    if len(payload) != 264 or payload[256:] != bytes(8):
        raise RuntimeError("PF0 status result slot changed")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    old = "    print('NATIVE', entry())"
    new = ("    result = entry()\n"
           "    fingerprint = read32(payload, 256)\n"
           "    old_status = read32(payload, 260)\n"
           f"    stage = 1 if fingerprint == {expected} else 0 if fingerprint == {erased} else 2\n"
           f"    print('{label}', result, stage, old_status)")
    if template.count(old) != 1:
        raise RuntimeError("loader output line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(f"# Read-only PF{index} block: 0 erased, 1 complete, 2 other.\n" +
                      template.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
                              .replace(old, new), encoding="utf-8")
    return {"program": str(output),
            "program_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "expected_complete": f"{label} 42 1 255",
            "expected_erased": f"{label} 42 0 255",
            "scope": "read-only staged block and old hook status"}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "deliver/Pf0Status14.py")
    args = parser.parse_args()
    print(json.dumps(build(args.output.resolve()), indent=2))
