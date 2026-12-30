"""Build an isolated read-only GD11 target-state probe from pinned v7 bytes.

GDBLOCK 42: erased; 43: compatible partial; 44: complete;
46: incompatible target; 47: wrong OS. No preceding-block check or write.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct

from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload
import run_resident_v7_usb as v7


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build(output: Path) -> dict:
    if (not output.resolve().is_relative_to((ROOT / ".build").resolve()) or
            output.exists()):
        raise RuntimeError("GD11 state probe needs a new disposable .build directory")
    metadata = v7.package()
    stage = metadata["by_index"][11]
    manifest = metadata["stages"]
    data = (v7.PACKAGE / "GCFIXD.data.bin").read_bytes()
    target = int(stage["target_vma"], 16)
    offset = 11 * 256
    expected = data[offset:offset + 256]
    if (len(data) != 12288 or digest(data) != manifest["target_data_sha256"] or
            stage["label"] != "data" or stage["bytes"] != 256 or
            target != manifest["target_data_vma"] + offset or
            digest(expected) != stage["content_sha256"]):
        raise RuntimeError("pinned GD11 target does not match v7 package")
    output.mkdir(parents=True)
    words = struct.unpack("<64I", expected)
    source_lines = [
        "#include <stdint.h>",
        "#define TAG(value) (((value) << 1) | 1u)",
        "uint32_t evo_entry(void *self, uint32_t nargs, uint32_t nkw) {",
        "  (void)self; (void)nargs; (void)nkw;",
        "  if (*(volatile const uint32_t *)0x00382504u != 0xf0002500u ||",
        "      *(volatile const uint32_t *)0x00384a5cu != 0xb08db5f0u ||",
        "      *(volatile const uint32_t *)0x003af12cu != 0x8010f8d0u ||",
        "      *(volatile const uint32_t *)0x00674350u != 0x96f3b83du) return TAG(47);",
        "  volatile uint32_t wanted[64];",
    ]
    source_lines.extend(f"  wanted[{i}] = 0x{word:08x}u;" for i, word in enumerate(words))
    source_lines.extend((
        "  volatile const uint8_t *expected = (volatile const uint8_t *)wanted;",
        f"  volatile const uint8_t *actual = (volatile const uint8_t *)0x{target:08x}u;",
        "  uint32_t erased=1u, complete=1u, compatible=1u;",
        "  for (uint32_t i=0u; i<256u; ++i) {",
        "    uint32_t prior=actual[i], desired=expected[i];",
        "    if ((prior & desired) != desired) compatible=0u;",
        "    if (prior != 255u) erased=0u;",
        "    if (prior != desired) complete=0u;",
        "  }",
        "  if (erased) return TAG(42);",
        "  if (complete) return TAG(44);",
        "  return compatible ? TAG(43) : TAG(46);",
        "}", "",
    ))
    source = output / "GD11ST.c"
    source.write_text("\n".join(source_lines), encoding="utf-8")
    native, _ = compile_payload(source, output / "native")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    marker = "print('NATIVE', entry())"
    if template.count(marker) != 1:
        raise RuntimeError("native loader result line changed")
    program = output / "GD11ST.py"
    program.write_text(template.replace("__PAYLOAD_BYTES__", bytes_literal(native))
                       .replace(marker, "print('GDBLOCK', entry())"), encoding="utf-8")
    result = {"stage": 11, "program": str(program),
              "program_sha256": digest(program.read_bytes()),
              "source_sha256": digest(source.read_bytes()),
              "target_vma": stage["target_vma"],
              "target_sha256": stage["content_sha256"],
              "native_bytes": len(native),
              "codes": {"erased": 42, "compatible_partial": 43, "complete": 44,
                        "incompatible": 46, "wrong_os": 47},
              "scope": "read-only candidate; no physical USB transfer"}
    (output / "manifest.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.output), indent=2))
