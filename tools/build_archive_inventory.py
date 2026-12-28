"""Build a read-only Archive inventory with a RAM-list export for WebTILP."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

from build import ROOT, bytes_literal, compile_payload


RESULT_OFFSET = 320
RESULT_BYTES = 1552


def build(output: Path) -> tuple[int, str]:
    payload, _ = compile_payload(ROOT / "payload/archive_inventory.S",
                                 ROOT / ".build/archive-inventory-build")
    if (len(payload) != RESULT_OFFSET + RESULT_BYTES or
            payload[RESULT_OFFSET:] != bytes(RESULT_BYTES)):
        raise RuntimeError("inventory result buffer changed")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    old = "    print('NATIVE', entry())"
    new = """    result = entry()
    count = read32(payload, 320)
    next_header = read32(payload, 324)
    status = read32(payload, 328)
    print('INVENTORY', result, status, count, next_header)
    if result == 42 and status == 0 and count <= 20:
        from ti_system import store_list, recall_list
        busy = False
        try:
            recall_list('EVIAB')
            busy = True
        except Exception:
            pass
        values = [0x455649, count, next_header]
        for index in range(count):
            off = 336 + index * 48
            address = read32(payload, off)
            header = payload[off + 4:off + 48]
            length = read32(header, 16)
            kind = read32(header, 12)
            record_status = header[4]
            fingerprint = 2166136261
            for byte in header:
                fingerprint = ((fingerprint ^ byte) * 16777619) & 0xffffffff
            tokens = []
            for j in range(28, 44, 2):
                token = header[j] | (header[j + 1] << 8)
                if token == 0:
                    break
                if 0xe800 <= token <= 0xe819:
                    tokens.append(chr(65 + token - 0xe800))
                else:
                    tokens.append('%04X' % token)
            print('REC', index, address, length, kind,
                  record_status, ''.join(tokens), hex(fingerprint))
            values.extend((address, length, kind, record_status,
                           fingerprint & 65535, fingerprint >> 16))
        digest = 2166136261
        for value in values:
            for shift in (0, 8, 16):
                digest = ((digest ^ ((value >> shift) & 255)) * 16777619) & 0xffffffff
        if busy:
            print('EVIAB NAME BUSY')
        else:
            store_list('EVIAB', values)
            saved = recall_list('EVIAB')
            if len(saved) != len(values) or any(int(saved[i]) != values[i]
                                                     for i in range(len(values))):
                print('EVIAB VERIFYFAIL')
            else:
                print('EVIAB', len(values), hex(digest))"""
    if template.count(old) != 1:
        raise RuntimeError("loader output line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        "# Read Archive headers; only EVIAB is written, in RAM. Export before Reset RAM.\n" +
        template.replace("__PAYLOAD_BYTES__", bytes_literal(payload)).replace(old, new),
        encoding="utf-8")
    return len(payload), hashlib.sha256(payload).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "deliver/ArchiveInventory.py")
    args = parser.parse_args()
    size, digest = build(args.output.resolve())
    print(f"{args.output}: {size} native bytes, SHA-256 {digest}")


if __name__ == "__main__":
    main()
