"""Build a read-only diagnostic for the unexpected retired Archive header."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

from build import ROOT, bytes_literal, compile_payload


def build(output: Path) -> tuple[int, str]:
    payload, _ = compile_payload(ROOT / "payload/record_status_probe.S",
                                 ROOT / ".build/record-status-probe-build")
    if len(payload) < 284 or payload[256:284] != bytes(28):
        raise RuntimeError("record-status result slot is missing or not zeroed")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    text = template.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
    old = "    print('NATIVE', entry())"
    new = ("    result = entry()\n"
           "    print('RECORD', result, read32(payload, 256), read32(payload, 260), read32(payload, 264))\n"
           "    print('NAME', read32(payload, 268), read32(payload, 272))\n"
           "    print('EXPLOIT', read32(payload, 276), read32(payload, 280))")
    if text.count(old) != 1:
        raise RuntimeError("loader output line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("# Read-only Archive record-status probe for OS 7.1.0.4421.\n" +
                      text.replace(old, new), encoding="utf-8")
    return len(payload), hashlib.sha256(payload).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "deliver/RecordStatus10.py")
    args = parser.parse_args()
    length, digest = build(args.output.resolve())
    print(f"{args.output}: {length} native bytes, SHA-256 {digest}")


if __name__ == "__main__":
    main()
