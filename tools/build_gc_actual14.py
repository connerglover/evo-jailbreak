"""Build a guarded read-only fingerprint probe at the physical GCBOOT address."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload
from build_gc_fix_base14 import SOURCE as BASE_SOURCE
from build_segmented_app_installer import fnv1a
from probe_current_icon_gc import records


DATA = 0x00FC0B34
HEADER = 0x00FC1B34


def build(output: Path) -> dict:
    source_text = BASE_SOURCE.replace(
        "    ldr r6,=0x00fc0914",
        """    ldr r0,=0x00fc1b34
    ldr r1,[r0]
    ldr r2,=0x23455432
    cmp r1,r2
    bne wrong_layout
    ldrb r1,[r0,#4]
    cmp r1,#255
    bne wrong_layout
    ldr r1,[r0,#16]
    cmp r1,#4096
    bne wrong_layout
    ldr r1,[r0,#28]
    ldr r2,=0xe802e806
    cmp r1,r2
    bne wrong_layout
    ldr r1,[r0,#32]
    ldr r2,=0xe80ee801
    cmp r1,r2
    bne wrong_layout
    ldr r1,[r0,#36]
    ldr r2,=0xe813e80e
    cmp r1,r2
    bne wrong_layout
    ldr r6,=0x00fc0b34"""
    ).replace("    ldr r6,=0x00fc1914", "    ldr r6,=0x00fc1b34").replace(
        "wrong_os:\n", "wrong_layout:\n    movs r0,#93\n    pop {r4-r7,pc}\nwrong_os:\n")
    if ("0x00fc0914" in source_text or "0x00fc1914" in source_text or
            "wrong_layout:" not in source_text):
        raise RuntimeError("GCBOOT address replacement failed")
    scratch = ROOT / ".build/gc-actual14-build"
    scratch.mkdir(parents=True, exist_ok=True)
    source = scratch / "gc_actual14.S"
    source.write_text(source_text, encoding="utf-8")
    payload, _ = compile_payload(source, scratch / "native")
    if len(payload) != 264 or payload[256:] != bytes(8):
        raise RuntimeError("actual GCBOOT fingerprint result slot changed")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    old = "    print('NATIVE', entry())"
    new = ("    status = entry()\n"
           "    print('GCACTUAL', status, hex(read32(payload, 256)), hex(read32(payload, 260)))")
    if template.count(old) != 1:
        raise RuntimeError("loader result line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("# Read-only active GCBOOT fingerprint at the physical address.\n" +
                      template.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
                              .replace(old, new), encoding="utf-8")
    image = (ROOT / ".build/post-gc-order-hypothesis/working.flash").read_bytes()
    record = records(image)["GCBOOT"]
    if (record["data"], record["header"], record["length"], record["status"]) != (
            DATA, HEADER, 4096, 255):
        raise RuntimeError("hypothesis fixture no longer has expected GCBOOT")
    data = image[16 + DATA:16 + HEADER]
    header = image[16 + HEADER:16 + HEADER + 44]
    return {"program": str(output),
            "program_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "hypothesis_expected_line":
                f"GCACTUAL 42 0x{fnv1a(data):08x} 0x{fnv1a(header):08x}",
            "scope": "guarded read-only physical GCBOOT fingerprint"}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "deliver/GcActual14.py")
    args = parser.parse_args()
    print(json.dumps(build(args.output.resolve()), indent=2))
