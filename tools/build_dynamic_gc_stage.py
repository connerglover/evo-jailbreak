"""Build one emulator-only layout-relative GCFIXC data module."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import struct

from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload
from build_checkpoint_append_probe import FIXTURE_MANIFEST
from build_gc_boot_record import build as build_record
from build_segmented_app_installer import fnv1a
from install_checkpoint import record as checkpoint_record


def name_words(name: str) -> tuple[int, int, int]:
    encoded = [0xE800 + ord(ch) - ord("A") for ch in name]
    return struct.unpack("<3I", struct.pack("<6H", *encoded))


def build(output: Path, block: int = 0, *, module_only: bool = False,
          record_data: bytes | None = None,
          checkpoint_manifest: bytes = FIXTURE_MANIFEST) -> dict:
    if not 0 <= block < 24:
        raise ValueError("GCFIXC has exactly 24 data blocks")
    output.parent.mkdir(parents=True, exist_ok=True)
    if record_data is None:
        record, _, _ = build_record(output.parent / "record", runner=True,
                                    restore_15=True,
                                    checkpoint_manifest=FIXTURE_MANIFEST)
        data = bytearray(record)
        data[20:28] = b"GCFIXC\0\0"
    else:
        data = bytearray(record_data)
        if len(data) != 6144 or data[20:28] != b"GCFIXC\0\0":
            raise ValueError("prebuilt GCFIXC record has wrong size or name")
    offset = block * 256
    raw = data[offset:offset + 256]
    words = struct.unpack("<64I", raw)
    replacements = {
        "@BLOCK_OFFSET@": str(offset),
        "@PREFIX_FNV@": f"0x{fnv1a(data[:offset]):08x}",
        "@CHECKPOINT_FNV@": f"0x{fnv1a(b''.join(checkpoint_record('EVCKPA', checkpoint_manifest, 7, 23))):08x}",
        "@WORD_ASSIGNMENTS@": "\n".join(
            f"    wanted[{at}] = 0x{value:08x}u;"
            for at, value in enumerate(words)),
    }
    for prefix, name in (("OLD", "GCFIXB"), ("CHECK", "EVCKPA")):
        for at, value in enumerate(name_words(name)):
            replacements[f"@{prefix}_WORD{at}@"] = f"0x{value:08x}"
    source = (ROOT / "payload/archive_dynamic_gc_stage.c.in").read_text(
        encoding="utf-8")
    for placeholder, value in replacements.items():
        if source.count(placeholder) != 1:
            raise RuntimeError(f"missing or repeated {placeholder}")
        source = source.replace(placeholder, value)
    c_file = output.with_suffix(".c")
    c_file.write_text(source, encoding="utf-8")
    payload, _ = compile_payload(c_file, output.parent / f"native-{output.stem}")
    loader = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    output.write_text(
        "# Emulator-only layout-relative stage; never use on hardware.\n" +
        ("PAYLOAD = " + bytes_literal(payload) + "\n" if module_only else
         loader.replace("__PAYLOAD_BYTES__", bytes_literal(payload))),
        encoding="utf-8")
    return {"block": block, "offset": offset, "payload_bytes": len(payload),
            "program_bytes": output.stat().st_size,
            "program_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "data_sha256": hashlib.sha256(raw).hexdigest(),
            "module_only": module_only,
            "output": str(output)}


if __name__ == "__main__":
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--block", type=int, default=0)
    parser.add_argument("--module-only", action="store_true")
    args = parser.parse_args()
    print(json.dumps(build(args.output.resolve(), args.block,
                           module_only=args.module_only), indent=2))
