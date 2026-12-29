"""Build a read-only interrupted-stage probe for the GCFIXB replacement."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct

from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload
from build_gc_boot_record import build as build_record
from build_gc_stage_status16 import SOURCE
from build_segmented_app_installer import fnv1a
from build_gc_home_fix15 import PHYSICAL_ORDER


START = PHYSICAL_ORDER.free_header - 4096
HEADER = PHYSICAL_ORDER.free_header
OLD_HEADER = PHYSICAL_ORDER.old_header
LOWER_HEADER = 0x00FC0B08


def build(output: Path, *, expected_data_sha256: str | None = None,
          expected_header_sha256: str | None = None) -> dict:
    scratch = ROOT / ".build/gc-home-fix15-status-build"
    scratch.mkdir(parents=True, exist_ok=True)
    data, meta, _ = build_record(scratch / "record", runner=True,
                                 restore_15=True)
    data, meta = bytearray(data), bytearray(meta)
    data[20:28] = b"GCFIXB\0\0"
    struct.pack_into("<8H", meta, 28,
                     *(0xE800 + ord(ch) - ord("A") for ch in "GCFIXB"), 0, 0)
    data, meta = bytes(data), bytes(meta)
    if len(data) != 4096 or len(meta) != 44:
        raise RuntimeError("GCFIXB record size changed")
    if expected_data_sha256 is None or expected_header_sha256 is None:
        manifest = json.loads((output.parent / "manifest.json").read_text(
            encoding="utf-8"))
        expected_data_sha256 = manifest["new_data_sha256"]
        expected_header_sha256 = manifest["new_header_sha256"]
    if (hashlib.sha256(data).hexdigest() != expected_data_sha256 or
            hashlib.sha256(meta).hexdigest() != expected_header_sha256):
        raise RuntimeError("GCFIXB status probe differs from packaged installer")
    regions = [(START + offset, 1024) for offset in range(0, 4096, 1024)]
    regions.append((HEADER, 44))
    expected = tuple(fnv1a(data[offset:offset + 1024])
                     for offset in range(0, 4096, 1024)) + (fnv1a(meta),)
    erased = tuple(fnv1a(b"\xff" * length) for _, length in regions)
    header_tail = fnv1a(b"\xff" * 4 + meta[4:])
    result_bytes = 4 * len(regions) + 12
    assembly = (SOURCE.replace("@REGION_COUNT@", str(len(regions)))
                .replace("@RESULT_BYTES@", str(result_bytes))
                .replace("@REGIONS@", "\n".join(
                    f"    .word 0x{address:08x}, {length}"
                    for address, length in regions))
                .replace("@STATUSES@", "\n".join(
                    f"    .word 0x{address:08x}"
                    for address in (OLD_HEADER, HEADER, LOWER_HEADER))))
    source = scratch / "status.S"
    source.write_text(assembly, encoding="utf-8")
    payload, _ = compile_payload(source, scratch / "native")
    if len(payload) != 256 + result_bytes or payload[256:] != bytes(result_bytes):
        raise RuntimeError("GCFIXB status RAM result slot changed")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    original = "    print('NATIVE', entry())"
    replacement = (
        "    result = entry()\n"
        f"    expected = {expected!r}\n"
        f"    erased = {erased!r}\n"
        f"    header_tail = {header_tail}\n"
        "    actual = tuple(read32(payload, 256 + 4 * i) for i in range(5))\n"
        "    stage = tuple(1 if actual[i] == expected[i] else 0 if actual[i] == erased[i] else 3 if i == 4 and actual[i] == header_tail else 2 for i in range(5))\n"
        "    old = tuple(read32(payload, 276 + 4 * i) for i in range(3))\n"
        "    print('GBSTAGE', result, *stage)\n"
        "    print('GBSTATUS', *old)")
    if template.count(original) != 1:
        raise RuntimeError("loader output line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        "# Read-only GCFIXB progress: 0 erased, 1 complete, 2 other, 3 header tail.\n"
        + template.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
                  .replace(original, replacement), encoding="utf-8")
    return {"program": str(output),
            "program_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "expected_after_GB0": ["GBSTAGE 42 1 0 0 0 0",
                                   "GBSTATUS 255 255 255"],
            "scope": "read-only Archive status; emulator control required before hardware"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "deliver/GcHomeFix15/GBSTAT.py")
    args = parser.parse_args()
    print(json.dumps(build(args.output.resolve()), indent=2))
