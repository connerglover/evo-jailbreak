"""Build a read-only status and fingerprint probe for GCFIXA installation."""

from __future__ import annotations

import hashlib
from pathlib import Path

from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload


SOURCE = """/* Read only the GCFIXA record and old/new status bytes. */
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
    ldr r0,=0x00fbf8e8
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
    str r2,[r0],#4
    ldr r1,=0x00fc1918
    ldrb r2,[r1]
    str r2,[r0],#4
    ldr r1,=0x00fc08ec
    ldrb r2,[r1]
    str r2,[r0]
    movs r0,#85
    pop {r4-r7,pc}
wrong_os:
    movs r0,#89
    pop {r4-r7,pc}
.ltorg
.org 256
result:
    .space 12
"""


def build(output: Path, old_header: int = 0x00FC1914, *,
          new_header: int = 0x00FC08E8,
          record_fnv: int = 0x13123DB4,
          new_length: int = 4096,
          label: str = "GCFIX") -> dict:
    scratch = ROOT / ".build/gc-fix-postflight14-build"
    scratch.mkdir(parents=True, exist_ok=True)
    source = scratch / "gc_fix_postflight14.S"
    source.write_text(SOURCE.replace("0x00fbf8e8", "@NEW_DATA@")
                            .replace("ldr r1,=4140", f"ldr r1,={new_length + 44}")
                            .replace("0x00fc1918", "@OLD_STATUS@")
                            .replace("0x00fc08ec", "@NEW_STATUS@")
                            .replace("@NEW_DATA@", f"0x{new_header - new_length:08x}")
                            .replace("@OLD_STATUS@", f"0x{old_header + 4:08x}")
                            .replace("@NEW_STATUS@", f"0x{new_header + 4:08x}"),
                      encoding="utf-8")
    payload, _ = compile_payload(source, scratch / "native")
    if len(payload) != 268 or payload[256:] != bytes(12):
        raise RuntimeError("postflight result slot changed")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    old = "    print('NATIVE', entry())"
    new = ("    status = entry()\n"
           "    fingerprint = read32(payload, 256)\n"
           "    retired = read32(payload, 260)\n"
           "    active = read32(payload, 264)\n"
           f"    print({label!r}, status, 'OK' if (fingerprint == 0x{record_fnv:08x} and retired == 0 and active == 255) else 'MISMATCH', hex(fingerprint), retired, active)")
    if template.count(old) != 1:
        raise RuntimeError("loader result line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("# Read-only GCFIXA postflight probe.\n" +
                      template.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
                              .replace(old, new), encoding="utf-8")
    return {"program": str(output),
            "program_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "expected_line": f"{label} 42 OK 0x{record_fnv:08x} 0 255",
            "scope": "read-only postflight; OS 7.1.0.4421 exact layout"}


if __name__ == "__main__":
    import argparse
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "deliver/GcFixPostflight14.py")
    args = parser.parse_args()
    print(json.dumps(build(args.output.resolve()), indent=2))
