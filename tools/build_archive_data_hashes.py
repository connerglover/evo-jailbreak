"""Build a read-only Archive data fingerprint probe for WebTILP exports."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

from build import ROOT, bytes_literal, compile_payload


def build(output: Path) -> tuple[int, str]:
    payload, _ = compile_payload(ROOT / "payload/archive_data_hashes.S",
                                 ROOT / ".build/archive-data-hashes-build")
    if len(payload) != 412 or payload[320:] != bytes(92):
        raise RuntimeError("Archive hash result buffer changed")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    old = "    print('NATIVE', entry())"
    new = """    result = entry()
    count = read32(payload, 320)
    next_header = read32(payload, 324)
    status = read32(payload, 328)
    print('HASHES', result, status, count, next_header)
    if result == 42 and status == 0 and count <= 20:
        from ti_system import store_list, recall_list
        busy = False
        try:
            recall_list('EVHAA')
            busy = True
        except Exception:
            pass
        values = [0x455648, count, next_header]
        for index in range(count):
            value = read32(payload, 332 + 4 * index)
            values.extend((value & 65535, value >> 16))
        digest = 2166136261
        for value in values:
            for shift in (0, 8, 16):
                digest = ((digest ^ ((value >> shift) & 255)) * 16777619) & 0xffffffff
        if busy:
            print('EVHAA NAME BUSY')
        else:
            store_list('EVHAA', values)
            saved = recall_list('EVHAA')
            if len(saved) != len(values) or any(int(saved[i]) != values[i]
                                                     for i in range(len(values))):
                print('EVHAA VERIFYFAIL')
            else:
                print('EVHAA', len(values), hex(digest))"""
    if template.count(old) != 1:
        raise RuntimeError("loader output line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        "# Hash Archive record data read-only; only EVHAA is written, in RAM.\n" +
        template.replace("__PAYLOAD_BYTES__", bytes_literal(payload)).replace(old, new),
        encoding="utf-8")
    return len(payload), hashlib.sha256(payload).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "deliver/ArchiveDataHashes.py")
    args = parser.parse_args()
    size, digest = build(args.output.resolve())
    print(f"{args.output}: {size} native bytes, SHA-256 {digest}")


if __name__ == "__main__":
    main()
