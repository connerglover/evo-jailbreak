"""Build a read-only guest Archive header diagnostic for OS 7.1.0.4421."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

from build import ROOT, bytes_literal, compile_payload


RESULT_OFFSET = 256


def build(output: Path, *, holder_size: int = 1536) -> tuple[int, str]:
    if holder_size < 1536 or holder_size > 512 * 1024 or holder_size % 4:
        raise ValueError("holder size must be 1536..524288 and four-byte aligned")
    span = holder_size + 556
    payload, _ = compile_payload(ROOT / "payload/archive_layout_probe.S",
                                 ROOT / ".build/archive-layout-probe-build",
                                 () if holder_size == 1536 else
                                 (f"EVO_PROBE_SPAN={span}",))
    if len(payload) < RESULT_OFFSET + 12 or payload[RESULT_OFFSET:RESULT_OFFSET + 12] != bytes(12):
        raise RuntimeError("Archive layout result slot is missing or not zeroed")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    text = template.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
    old = "    print('NATIVE', entry())"
    new = ("    result = entry()\n"
           "    count = read32(payload, 256)\n"
           "    next_header = read32(payload, 260)\n"
           "    status = read32(payload, 264)\n"
           "    print('ARCHIVE', result, status, count, next_header)")
    if text.count(old) != 1:
        raise RuntimeError("loader output line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    header = ("# Archive layout diagnostic for TI-84 Evo OS 7.1.0.4421.\n"
              "# Output: ARCHIVE 42 status header_count next_header_address_decimal\n"
              f"# Status 0 means the {holder_size + 600}-byte candidate target is erased.\n"
              "# Emulator-validated; physical behavior has not been checked.\n")
    output.write_text(header + text.replace(old, new), encoding="utf-8")
    return len(payload), hashlib.sha256(payload).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "deliver/ArchiveLayout.py")
    parser.add_argument("--holder-size", type=int, default=1536,
                        help="size of the App holder data to check (default 1536)")
    args = parser.parse_args()
    length, digest = build(args.output.resolve(), holder_size=args.holder_size)
    print(f"{args.output}: {length} native bytes, SHA-256 {digest}")
    print("Output: ARCHIVE <42> <status> <physical-header-count> <next-header-address>")
    print(f"status 0 means the {args.holder_size + 600}-byte target is erased; 1 wrong OS; 2 bounds; 3 header; 4 range occupied; 5 retired record")


if __name__ == "__main__":
    main()
