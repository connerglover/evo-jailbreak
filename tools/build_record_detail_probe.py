"""Build a read-only 32-byte Archive record-data probe."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

from build import ROOT, bytes_literal, compile_payload


def build(output: Path, *, header_vma: int = 0x00FC41B8) -> tuple[int, str]:
    if not 0x680000 <= header_vma <= 0xFFFFD4 or header_vma % 4:
        raise ValueError("Archive header address is outside the supported range")
    payload, _ = compile_payload(ROOT / "payload/record_detail_probe.S",
                                 ROOT / ".build/record-detail-probe-build",
                                 (f"EVO_RECORD_HEADER=0x{header_vma:08x}",))
    if len(payload) < 288 or payload[256:288] != bytes(32):
        raise RuntimeError("record-detail result slot is missing or not zeroed")
    text = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    text = text.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
    old = "    print('NATIVE', entry())"
    new = "    result = entry()\n" + "\n".join(
        f"    print('D{index}', hex(read32(payload, {256 + index * 8})), "
        f"hex(read32(payload, {260 + index * 8})))"
        for index in range(4))
    if text.count(old) != 1:
        raise RuntimeError("loader output line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(f"# Read-only data-prefix probe for Archive header 0x{header_vma:08x}.\n" +
                      text.replace(old, new), encoding="utf-8")
    return len(payload), hashlib.sha256(payload).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "deliver/RecordDetail10.py")
    parser.add_argument("--header-vma", type=lambda value: int(value, 0),
                        default=0x00FC41B8)
    args = parser.parse_args()
    length, digest = build(args.output.resolve(), header_vma=args.header_vma)
    print(f"{args.output}: {length} native bytes, SHA-256 {digest}")


if __name__ == "__main__":
    main()
