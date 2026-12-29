"""Build a read-only probe for the staged GCBOOT record and retired hooks."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload
from build_gc_boot_record import build as build_record
from build_gc_upgrade16 import OLD_BOOTS
from build_segmented_app_installer import fnv1a


SOURCE = """/* Fingerprint GCBOOT and inspect old statuses; no flash writes. */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push {r4-r6,lr}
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
    ldr r0,=@RECORD_START@
    ldr r1,=@RECORD_SIZE@
    ldr r2,=0x811c9dc5
    ldr r3,=0x01000193
next_byte:
    ldrb r4,[r0],#1
    eor r2,r2,r4
    muls r2,r3
    subs r1,#1
    bne next_byte
    adr r5,result
    str r2,[r5],#4
    adr r6,status_addresses
    movs r4,#3
next_status:
    ldr r0,[r6],#4
    ldrb r1,[r0,#4]
    str r1,[r5],#4
    subs r4,#1
    bne next_status
    movs r0,#85
    pop {r4-r6,pc}
wrong_os:
    movs r0,#89
    pop {r4-r6,pc}
.ltorg
.align 2
status_addresses:
@ADDRESSES@
.org 256
result:
    .space 16
"""


def build(output: Path, *, runner: bool = False) -> dict:
    scratch = ROOT / ".build/gc-postflight16-build"
    scratch.mkdir(parents=True, exist_ok=True)
    data, meta, _ = build_record(scratch / "record", runner=runner)
    fingerprint = fnv1a(data + meta)
    source = scratch / "gc_postflight16.S"
    source.write_text(SOURCE.replace("@RECORD_START@", f"0x{0x00FC1290 - len(data):08x}")
                      .replace("@RECORD_SIZE@", str(len(data) + len(meta))).replace(
        "@ADDRESSES@", "\n".join(f"    .word 0x{address:08x}"
                                 for address in OLD_BOOTS)), encoding="utf-8")
    payload, _ = compile_payload(source, scratch / "native")
    if len(payload) != 272 or payload[256:] != bytes(16):
        raise RuntimeError("GC postflight RAM result slot changed")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    old = "    print('NATIVE', entry())"
    if runner:
        # The pinned MicroPython loader's freed-block check is sensitive to
        # whether this script has a heap-allocated integer constant. Keep the
        # validated large literal and derive the current fingerprint afterward.
        mask = 0xb5302c7a ^ fingerprint
        bytes_from_high = [(mask >> shift) & 255 for shift in (24, 16, 8, 0)]
        expected_source = (
            "    expected = 0xb5302c7a\n"
            "    expected ^= " + " | ".join(
                f"(0x{value:02x} << {shift})" if shift else f"0x{value:02x}"
                for value, shift in zip(bytes_from_high, (24, 16, 8, 0))) + "\n")
    else:
        expected_source = f"    expected = 0x{fingerprint:08x}\n"
    new = ("    result = entry()\n"
           "    fingerprint = read32(payload, 256)\n"
           "    statuses = tuple(read32(payload, 260 + 4 * index) for index in range(3))\n"
           + expected_source +
           "    state = 'OK' if fingerprint == expected and statuses == (0, 0, 0) else 'CHECK'\n"
           "    print('GCPOST', result, state, hex(fingerprint), *statuses)")
    if template.count(old) != 1:
        raise RuntimeError("loader output line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("# Read-only GCBOOT fingerprint and old-hook statuses.\n" +
                      template.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
                              .replace(old, new), encoding="utf-8")
    return {"program": str(output),
            "program_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "record_fnv1a32": f"0x{fingerprint:08x}",
            "scope": "read-only; emulator validation required before hardware"}


if __name__ == "__main__":
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "deliver/GcPostflight16.py")
    parser.add_argument("--runner", action="store_true")
    args = parser.parse_args()
    print(json.dumps(build(args.output.resolve(), runner=args.runner), indent=2))
