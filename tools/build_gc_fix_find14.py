"""Build a read-only Archive scan for active GCFIXA before and after GC."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload
from build_gc_find14 import SOURCE as GCBOOT_SOURCE


def build(output: Path) -> dict:
    source_text = (GCBOOT_SOURCE
                   .replace("0xe80ee801", "0xe808e805")
                   .replace("0xe813e80e", "0xe800e817"))
    if ("0xe80ee801" in source_text or "0xe813e80e" in source_text or
            source_text == GCBOOT_SOURCE):
        raise RuntimeError("GCFIXA name token replacement failed")
    scratch = ROOT / ".build/gc-fix-find14-build"
    scratch.mkdir(parents=True, exist_ok=True)
    source = scratch / "gc_fix_find14.S"
    source.write_text(source_text, encoding="utf-8")
    payload, _ = compile_payload(source, scratch / "native")
    if len(payload) != 340 or payload[320:] != bytes(20):
        raise RuntimeError("GCFIXA finder result slot changed")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    old = "    print('NATIVE', entry())"
    new = ("    status = entry()\n"
           "    print('GCFIXFIND', status, read32(payload, 320), read32(payload, 324), read32(payload, 328))\n"
           "    print('GCFIXSTATE', read32(payload, 332), read32(payload, 336))")
    if template.count(old) != 1:
        raise RuntimeError("loader output line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("# Read-only active GCFIXA Archive search; no flash writes.\n" +
                      template.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
                              .replace(old, new), encoding="utf-8")
    return {"program": str(output),
            "program_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "expected_before_gc": ["GCFIXFIND 42 15 16517352 4096",
                                   "GCFIXSTATE 255 16513212"],
            "expected_after_gc": ["GCFIXFIND 42 14 16521492 4096",
                                  "GCFIXSTATE 255 16517352"],
            "scope": "read-only bounded active GCFIXA search"}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "deliver/GcFixFind14.py")
    args = parser.parse_args()
    print(json.dumps(build(args.output.resolve()), indent=2))
