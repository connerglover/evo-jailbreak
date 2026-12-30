"""Generate a read-only v7 data-block probe for a disposable guest.

The probe derives its address and expected bytes from the verified v7 package.
It checks every preceding data byte, then classifies the next 256-byte block:
42 erased, 43 compatible partial, 44 complete, 45 prefix mismatch,
46 incompatible target, 47 wrong OS. It has no flash-write call.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct

from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload
from build_segmented_app_installer import fnv1a
import run_resident_v7_usb as v7


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def build(index: int, output: Path) -> dict:
    if (not output.resolve().is_relative_to((ROOT / ".build").resolve()) or
            output.exists()):
        raise RuntimeError("block probe needs a new disposable .build directory")
    metadata = v7.package()
    stage = metadata["by_index"].get(index)
    if not stage or index < 2 or stage["label"] != "data" or stage["bytes"] != 256:
        raise RuntimeError("only a packaged GD02 onward data block is supported")
    manifest = metadata["stages"]
    data = (v7.PACKAGE / "GCFIXD.data.bin").read_bytes()
    if len(data) != 12288 or digest(data) != manifest["target_data_sha256"]:
        raise RuntimeError("pinned GCFIXD source data differs")
    start = manifest["target_data_vma"]
    target = int(stage["target_vma"], 16)
    offset = index * 256
    if (target != start + offset or offset + 256 > len(data) or
            digest(data[offset:offset + 256]) != stage["content_sha256"]):
        raise RuntimeError("packaged data stage does not match its manifest")
    output.mkdir(parents=True)
    words = struct.unpack("<64I", data[offset:offset + 256])
    c = ["#include <stdint.h>",
         "#define TAG(value) (((value) << 1) | 1u)",
         "static inline uint32_t fnv(uint32_t at, uint32_t length) {",
         "  uint32_t hash = 2166136261u;",
         "  for (uint32_t i = 0; i < length; ++i)",
         "    hash = (hash ^ *(volatile const uint8_t *)(uintptr_t)(at+i)) * 16777619u;",
         "  return hash;",
         "}",
         "uint32_t evo_entry(void *self, uint32_t nargs, uint32_t nkw) {",
         "  (void)self; (void)nargs; (void)nkw;",
         "  if (*(volatile const uint32_t *)0x00382504u != 0xf0002500u ||",
         "      *(volatile const uint32_t *)0x00384a5cu != 0xb08db5f0u ||",
         "      *(volatile const uint32_t *)0x003af12cu != 0x8010f8d0u ||",
         "      *(volatile const uint32_t *)0x00674350u != 0x96f3b83du) return TAG(47);",
         f"  if (fnv(0x{start:08x}u,{offset}u) != 0x{fnv1a(data[:offset]):08x}u)",
         "    return TAG(45);",
         "  volatile uint32_t wanted[64];"]
    c.extend(f"  wanted[{i}] = 0x{word:08x}u;" for i, word in enumerate(words))
    c.extend((
        "  volatile const uint8_t *expected = (volatile const uint8_t *)wanted;",
        f"  volatile const uint8_t *actual = (volatile const uint8_t *)0x{target:08x}u;",
        "  uint32_t erased=1u, complete=1u;",
        "  for (uint32_t i=0u; i<256u; ++i) {",
        "    uint32_t prior=actual[i], desired=expected[i];",
        "    if ((prior & desired) != desired) return TAG(46);",
        "    if (prior != 255u) erased=0u;",
        "    if (prior != desired) complete=0u;",
        "  }",
        "  if (erased) return TAG(42);",
        "  return complete ? TAG(44) : TAG(43);",
        "}", ""))
    source = output / f"GDBK{index:02d}.c"
    source.write_text("\n".join(c), encoding="utf-8")
    native, _ = compile_payload(source, output / "native")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    marker = "print('NATIVE', entry())"
    if template.count(marker) != 1:
        raise RuntimeError("native loader result line changed")
    program = output / f"GDBK{index:02d}.py"
    program.write_text(template.replace("__PAYLOAD_BYTES__", bytes_literal(native))
                       .replace(marker, "print('GDBLOCK', entry())"),
                       encoding="utf-8")
    result = {"stage": index, "program": str(program),
              "program_sha256": digest(program.read_bytes()),
              "target_vma": stage["target_vma"], "target_sha256": stage["content_sha256"],
              "prefix_sha256": digest(data[:offset]), "native_bytes": len(native),
              "scope": "disposable emulator only; no physical USB mode"}
    (output / "manifest.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=int)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.index, args.output), indent=2))
