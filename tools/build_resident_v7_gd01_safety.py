"""Build an independent read-only GD00/GD01 block probe under .build only.

GD1SAFE 42 means GD00 is complete and GD01 is erased. 43 means GD01 has a
compatible partial write; 44 means complete; 45/46/47 refuse a mismatch.
The output is a research probe, not part of the pinned v7 hardware ZIP.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct

from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload
from build_segmented_app_installer import fnv1a


PACKAGE = ROOT / ".build/resident-distinct-postgc-candidate-v7"
OUTPUT = ROOT / ".build/v7-gd01-safety"


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def build(*, output: Path = OUTPUT,
          os_word_expected: int = 0x8010f8d0) -> dict:
    if (not 0 <= os_word_expected <= 0xffffffff or
            not output.resolve().is_relative_to((ROOT / ".build").resolve())):
        raise RuntimeError("GD1SAFE build target or OS expectation is unsafe")
    stages = json.loads((PACKAGE / "manifest.json").read_text(encoding="utf-8"))
    data = (PACKAGE / "GCFIXD.data.bin").read_bytes()
    if len(data) != 12288 or digest(data) != stages["target_data_sha256"]:
        raise RuntimeError("GCFIXD data differs from pinned v7 manifest")
    first, second = (stages["stages"][i] for i in (0, 1))
    start = stages["target_data_vma"]
    if (first["index"] != 0 or second["index"] != 1 or
            int(first["target_vma"], 16) != start or
            int(second["target_vma"], 16) != start + 256 or
            digest(data[:256]) != first["content_sha256"] or
            digest(data[256:512]) != second["content_sha256"]):
        raise RuntimeError("first two v7 block metadata entries differ")
    output.mkdir(parents=True, exist_ok=True)
    words = struct.unpack("<64I", data[256:512])
    c = ["#include <stdint.h>",
         "#include <stddef.h>",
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
         f"      *(volatile const uint32_t *)0x003af12cu != 0x{os_word_expected:08x}u ||",
         "      *(volatile const uint32_t *)0x00674350u != 0x96f3b83du) return TAG(47);",
         f"  if (fnv(0x{start:08x}u,256u) != 0x{fnv1a(data[:256]):08x}u)",
         "    return TAG(45);",
         "  volatile uint32_t wanted[64];"]
    c.extend(f"  wanted[{i}] = 0x{value:08x}u;" for i, value in enumerate(words))
    c.extend((
        "  volatile const uint8_t *expected = (volatile const uint8_t *)wanted;",
        f"  volatile const uint8_t *actual = (volatile const uint8_t *)0x{start+256:08x}u;",
        "  uint32_t erased=1u, complete=1u;",
        "  for (uint32_t i=0u; i<256u; ++i) {",
        "    uint32_t prior=actual[i], target=expected[i];",
        "    if ((prior & target) != target) return TAG(46);",
        "    if (prior != 255u) erased=0u;",
        "    if (prior != target) complete=0u;",
        "  }",
        "  if (erased) return TAG(42);",
        "  return complete ? TAG(44) : TAG(43);",
        "}", ""))
    source = output / "GD1SAFE.c"
    source.write_text("\n".join(c), encoding="utf-8")
    native, _ = compile_payload(source, output / "native")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    if template.count("print('NATIVE', entry())") != 1:
        raise RuntimeError("native loader result line changed")
    program = output / "GD1SAFE.py"
    program.write_text(template.replace("__PAYLOAD_BYTES__", bytes_literal(native))
                       .replace("print('NATIVE', entry())",
                                "print('GD1SAFE', entry())"), encoding="utf-8")
    result = {"program": str(program), "program_sha256": digest(program.read_bytes()),
              "native_bytes": len(native), "OS_word_expectation": f"0x{os_word_expected:08x}",
              "GD00_sha256": digest(data[:256]),
              "GD01_sha256": digest(data[256:512]),
              "scope": "read-only research probe; no hardware package change"}
    (output / "manifest.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    return result


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
