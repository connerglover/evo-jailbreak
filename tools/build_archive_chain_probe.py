"""Build a read-only, retired-record-aware Archive layout diagnostic."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

from build import ROOT, bytes_literal, compile_payload


RESULT_OFFSET = 320


def build(output: Path, *, span: int = 0) -> tuple[int, str]:
    if span < 0 or span > 512 * 1024 or span % 4:
        raise ValueError("span must be 0..524288 and four-byte aligned")
    payload, _ = compile_payload(ROOT / "payload/archive_chain_probe.S",
                                 ROOT / ".build/archive-chain-probe-build",
                                 (f"EVO_PROBE_SPAN={span}",))
    if (len(payload) != RESULT_OFFSET + 16 or
            payload[RESULT_OFFSET:] != bytes(16)):
        raise RuntimeError("Archive chain result slot changed")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    old = "    print('NATIVE', entry())"
    new = ("    status = entry()\n"
           "    print('ARCHCHAIN', status, read32(payload, 332), "
           "read32(payload, 320), read32(payload, 324), read32(payload, 328))")
    if template.count(old) != 1:
        raise RuntimeError("loader output line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        "# Read-only bounded Archive chain and erased-span diagnostic.\n"
        "# ARCHCHAIN 42 status physical_count active_count free_header\n"
        + template.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
                  .replace(old, new), encoding="utf-8")
    return len(payload), hashlib.sha256(output.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "deliver/ArchiveChain.py")
    parser.add_argument("--span", type=int, default=0,
                        help="also check this many erased bytes below the free header")
    args = parser.parse_args()
    length, digest = build(args.output.resolve(), span=args.span)
    print(f"{args.output}: {length} native bytes, SHA-256 {digest}")


if __name__ == "__main__":
    main()
