"""Build an emulator-only layout-relative Archive marker writer.

Never transfer the generated program to a physical calculator.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from build import ROOT, bytes_literal, compile_payload


def build(output: Path) -> tuple[int, str]:
    payload, _ = compile_payload(ROOT / "payload/archive_dynamic_write_probe.S",
                                 ROOT / ".build/archive-dynamic-write-build")
    if len(payload) != 328 or payload[320:] != bytes(8):
        raise RuntimeError("dynamic writer result slot changed")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    old = "    print('NATIVE', entry())"
    new = ("    result = entry()\n"
           "    print('DYNWRITE', result, read32(payload, 320), read32(payload, 324))")
    if template.count(old) != 1:
        raise RuntimeError("loader output line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("# Emulator-only dynamic Archive marker writer.\n"
                      "# Never transfer to physical hardware.\n" +
                      template.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
                              .replace(old, new), encoding="utf-8")
    return len(payload), hashlib.sha256(output.read_bytes()).hexdigest()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(build(args.output.resolve()))
