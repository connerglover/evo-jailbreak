"""Build a read-only GCBOOT stage-state probe for interrupted migrations."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload
from build_gc_boot_record import build as build_record
from build_gc_upgrade16 import HEADER, DATA_SIZE, OLD_BOOTS
from build_segmented_app_installer import fnv1a


SOURCE = """/* Hash staged Archive blocks and old status bytes; no flash writes. */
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
    adr r4,regions
    adr r5,result
    movs r6,#@REGION_COUNT@
next_region:
    ldr r0,[r4],#4
    ldr r1,[r4],#4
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
    bne next_region
    adr r4,status_addresses
    movs r6,#3
next_status:
    ldr r0,[r4],#4
    ldrb r1,[r0,#4]
    str r1,[r5],#4
    subs r6,#1
    bne next_status
    movs r0,#85
    pop {r4-r7,pc}
wrong_os:
    movs r0,#89
    pop {r4-r7,pc}
.ltorg
.align 2
regions:
@REGIONS@
status_addresses:
@STATUSES@
.org 256
result:
    .space @RESULT_BYTES@
"""


def build(output: Path, *, runner: bool = False) -> dict:
    scratch = ROOT / ".build/gc-stage-status16-build"
    scratch.mkdir(parents=True, exist_ok=True)
    data, meta, _ = build_record(scratch / "record", runner=runner)
    if len(data) != (4096 if runner else DATA_SIZE) or len(meta) != 44:
        raise RuntimeError("GCBOOT size changed")
    start = HEADER - len(data)
    regions = [(start + offset, 1024) for offset in range(0, len(data), 1024)]
    regions.append((HEADER, 44))
    expected = tuple(fnv1a(data[offset:offset + 1024])
                     for offset in range(0, len(data), 1024)) + (fnv1a(meta),)
    erased = tuple(fnv1a(b"\xff" * length) for _, length in regions)
    result_bytes = 4 * len(regions) + 12
    assembly = SOURCE.replace("@REGION_COUNT@", str(len(regions)))
    assembly = assembly.replace("@RESULT_BYTES@", str(result_bytes)).replace(
        "@REGIONS@", "\n".join(f"    .word 0x{address:08x}, {length}"
                              for address, length in regions)).replace(
        "@STATUSES@", "\n".join(f"    .word 0x{address:08x}"
                               for address in OLD_BOOTS))
    source = scratch / "gc_stage_status16.S"
    source.write_text(assembly, encoding="utf-8")
    payload, _ = compile_payload(source, scratch / "native")
    if len(payload) != 256 + result_bytes or payload[256:] != bytes(result_bytes):
        raise RuntimeError("GC stage status RAM result slot changed")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    old = "    print('NATIVE', entry())"
    new = ("    result = entry()\n"
           f"    expected = {expected!r}\n"
           f"    erased = {erased!r}\n"
           f"    actual = tuple(read32(payload, 256 + 4 * index) for index in range({len(regions)}))\n"
           f"    status = tuple(1 if actual[i] == expected[i] else 0 if actual[i] == erased[i] else 2 for i in range({len(regions)}))\n"
           f"    old = tuple(read32(payload, {256 + 4 * len(regions)} + 4 * index) for index in range(3))\n"
           "    print('GCSTAGE', result, *status)\n"
           "    print('OLD', *old)")
    if template.count(old) != 1:
        raise RuntimeError("loader output line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("# Read-only GCBOOT stage status: 0 erased, 1 complete, 2 partial/other.\n" +
                      template.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
                              .replace(old, new), encoding="utf-8")
    return {"program": str(output),
            "program_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "scope": "read-only; emulator validation required before hardware"}


if __name__ == "__main__":
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "deliver/GcStageStatus16.py")
    parser.add_argument("--runner", action="store_true")
    args = parser.parse_args()
    print(json.dumps(build(args.output.resolve(), runner=args.runner), indent=2))
