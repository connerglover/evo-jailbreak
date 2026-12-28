"""Build a read-only identity probe for the 500-byte retired record."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

from build import ROOT, bytes_literal, compile_payload


def build(output: Path, *, header_vma: int = 0x00FC41B8,
          record_length: int = 500) -> tuple[int, str]:
    if not 0x680000 <= header_vma <= 0xFFFFD4 or header_vma % 4:
        raise ValueError("Archive header address is outside the supported range")
    if not 64 <= record_length <= 0x980000:
        raise ValueError("record length is outside the supported range")
    payload, _ = compile_payload(ROOT / "payload/record_identity_probe.S",
                                 ROOT / ".build/record-identity-probe-build",
                                 (f"EVO_RECORD_HEADER=0x{header_vma:08x}",
                                  f"EVO_RECORD_LENGTH={record_length}"))
    if len(payload) < 312 or payload[256:312] != bytes(56):
        raise RuntimeError("record-identity result slot is missing or not zeroed")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    text = template.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
    old = "    print('NATIVE', entry())"
    new = "    result = entry()\n"
    for index in range(3):
        a, b = 256 + index * 8, 260 + index * 8
        new += (f"    print('H{index}', hex(read32(payload, {a})), "
                f"hex(read32(payload, {b})))\n")
    for index in range(4):
        a, b = 280 + index * 8, 284 + index * 8
        new += (f"    print('D{index + 4}', hex(read32(payload, {a})), "
                f"hex(read32(payload, {b})))\n")
    new = new.replace("    result = entry()", "    result = entry()\n    print('IDENT', result)", 1).rstrip()
    if text.count(old) != 1:
        raise RuntimeError("loader output line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(f"# Read-only identity probe for retired Archive record 0x{header_vma:08x}.\n" +
                      text.replace(old, new), encoding="utf-8")
    return len(payload), hashlib.sha256(payload).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "deliver/RecordIdentity10.py")
    parser.add_argument("--header-vma", type=lambda value: int(value, 0),
                        default=0x00FC41B8)
    parser.add_argument("--record-length", type=int, default=500)
    args = parser.parse_args()
    length, digest = build(args.output.resolve(), header_vma=args.header_vma,
                           record_length=args.record_length)
    print(f"{args.output}: {length} native bytes, SHA-256 {digest}")


if __name__ == "__main__":
    main()
