"""Build a read-only progress probe for the physical-order GCFIXA stages."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct

from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload
from build_gc_boot_record import build as build_record
from build_gc_stage_status16 import SOURCE
from build_segmented_app_installer import fnv1a


START = 0x00FBF8E8
HEADER = 0x00FC08E8
OLD_HEADER = 0x00FC1B34
LOWER_HEADER = 0x00FC0B08


def build(output: Path) -> dict:
    scratch = ROOT / ".build/gc-fix-physical-stage-status14-build"
    scratch.mkdir(parents=True, exist_ok=True)
    data, meta, _ = build_record(scratch / "record", runner=True)
    data = bytearray(data)
    meta = bytearray(meta)
    data[20:28] = b"GCFIXA\0\0"
    struct.pack_into("<8H", meta, 28,
                     *(0xE800 + ord(char) - ord("A") for char in "GCFIXA"), 0, 0)
    data, meta = bytes(data), bytes(meta)
    if len(data) != 4096 or len(meta) != 44:
        raise RuntimeError("GCFIXA record size changed")
    regions = [(START + offset, 1024) for offset in range(0, 4096, 1024)]
    regions.append((HEADER, 44))
    expected = tuple(fnv1a(data[offset:offset + 1024])
                     for offset in range(0, 4096, 1024)) + (fnv1a(meta),)
    erased = tuple(fnv1a(b"\xff" * length) for _, length in regions)
    header_tail = fnv1a(b"\xff" * 4 + meta[4:])
    result_bytes = 4 * len(regions) + 12
    assembly = SOURCE.replace("@REGION_COUNT@", str(len(regions)))
    assembly = assembly.replace("@RESULT_BYTES@", str(result_bytes)).replace(
        "@REGIONS@", "\n".join(f"    .word 0x{address:08x}, {length}"
                              for address, length in regions)).replace(
        "@STATUSES@", "\n".join(f"    .word 0x{address:08x}"
                               for address in (OLD_HEADER, HEADER, LOWER_HEADER)))
    source = scratch / "stage_status.S"
    source.write_text(assembly, encoding="utf-8")
    payload, _ = compile_payload(source, scratch / "native")
    if len(payload) != 256 + result_bytes or payload[256:] != bytes(result_bytes):
        raise RuntimeError("stage status result slot changed")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    old = "    print('NATIVE', entry())"
    new = ("    result = entry()\n"
           f"    expected = {expected!r}\n"
           f"    erased = {erased!r}\n"
           f"    header_tail = {header_tail}\n"
           "    actual = tuple(read32(payload, 256 + 4 * index) for index in range(5))\n"
           "    status = tuple(1 if actual[i] == expected[i] else 0 if actual[i] == erased[i] else 3 if i == 4 and actual[i] == header_tail else 2 for i in range(5))\n"
           "    old_status = read32(payload, 276)\n"
           "    new_status = read32(payload, 280)\n"
           "    lower_status = read32(payload, 284)\n"
           "    print('PFSTAGE', result, *status)\n"
           "    print('PFSTATUS', old_status, new_status, lower_status)")
    if template.count(old) != 1:
        raise RuntimeError("loader output line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("# Read-only GCFIXA progress: 0 erased, 1 complete, 2 other, 3 header tail.\n" +
                      template.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
                              .replace(old, new), encoding="utf-8")
    return {"program": str(output),
            "program_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "expected_initial": "PFSTAGE 42 0 0 0 0 0",
            "expected_final": "PFSTAGE 42 1 1 1 1 1",
            "scope": "read-only stage progress; emulator tests before hardware use"}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "deliver/GcFixPhysicalStageStatus14.py")
    args = parser.parse_args()
    print(json.dumps(build(args.output.resolve()), indent=2))
