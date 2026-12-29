"""Build the read-only emulator checkpoint selector for a manifest digest."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import struct

from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload
from build_checkpoint_append_probe import FIXTURE_MANIFEST


def build(output: Path, manifest_sha256: bytes = FIXTURE_MANIFEST) -> tuple[int, str]:
    if len(manifest_sha256) != 32:
        raise ValueError("manifest SHA-256 must be 32 bytes")
    template = (ROOT / "payload/archive_checkpoint_select.c.in").read_text(
        encoding="utf-8")
    words = struct.unpack("<8I", manifest_sha256)
    assignments = "\n".join(
        f"    expected_manifest[{at}] = 0x{value:08x}u;"
        for at, value in enumerate(words))
    output.parent.mkdir(parents=True, exist_ok=True)
    source = output.parent / f"{output.stem}-selector.c"
    source.write_text(template.replace("@MANIFEST_ASSIGNMENTS@", assignments),
                      encoding="utf-8")
    payload, _ = compile_payload(source, output.parent / f"native-{output.stem}-selector")
    loader = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    original = "    print('NATIVE', entry())"
    replacement = ("    value = entry()\n"
                   "    if value >= 0x1000000:\n"
                   "        print('CHECKSCAN', 42, value & 255, (value >> 8) & 65535)\n"
                   "    else:\n"
                   "        print('CHECKSCAN', value)")
    if loader.count(original) != 1:
        raise RuntimeError("loader output line changed")
    output.write_text("# Emulator-only read-only checkpoint selector.\n" +
                      loader.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
                            .replace(original, replacement), encoding="utf-8")
    return len(payload), hashlib.sha256(output.read_bytes()).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--manifest-sha256", default=FIXTURE_MANIFEST.hex())
    args = parser.parse_args()
    print(build(args.output.resolve(), bytes.fromhex(args.manifest_sha256)))
