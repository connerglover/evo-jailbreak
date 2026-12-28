"""Build a RAM-list export of the complete retired 500-byte AppVar record."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

from build import ROOT, bytes_literal, compile_payload


RECORD_LENGTH = 544


def build(output: Path) -> tuple[int, str]:
    payload, _ = compile_payload(ROOT / "payload/archive_record_backup.S",
                                 ROOT / ".build/archive-record-backup-build")
    if len(payload) < 256 + RECORD_LENGTH or payload[256:800] != bytes(RECORD_LENGTH):
        raise RuntimeError("backup result slot is missing or not zeroed")
    text = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    text = text.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
    old = "    print('NATIVE', entry())"
    new = """    result = entry()
    if result != 42:
        print('BACKUP', result)
    else:
        from ti_system import store_list, recall_list
        data = payload[256:800]
        busy = False
        for name in ('EVB01', 'EVB02'):
            try:
                recall_list(name)
                busy = True
            except Exception:
                pass
        packed = []
        for i in range(0, 544, 3):
            value = data[i]
            if i + 1 < 544:
                value |= data[i + 1] << 8
            if i + 2 < 544:
                value |= data[i + 2] << 16
            packed.append(value)
        if busy:
            print('NAME BUSY')
        else:
            store_list('EVB01', packed[:100])
            store_list('EVB02', packed[100:])
            first = recall_list('EVB01')
            second = recall_list('EVB02')
            if (len(first) != 100 or len(second) != 82 or
                    any(int(first[i]) != packed[i] for i in range(100)) or
                    any(int(second[i]) != packed[100 + i] for i in range(82))):
                print('VERIFYFAIL')
            else:
                digest = 2166136261
                for byte in data:
                    digest = ((digest ^ byte) * 16777619) & 0xffffffff
                print('BACKUP', result, 100, 82, hex(digest))"""
    if text.count(old) != 1:
        raise RuntimeError("loader output line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("# Copy retired AppVar record to RAM lists EVB01/EVB02; export before Reset RAM.\n" +
                      text.replace(old, new), encoding="utf-8")
    return len(payload), hashlib.sha256(payload).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "deliver/ArchiveRecordBackup10.py")
    args = parser.parse_args()
    length, digest = build(args.output.resolve())
    print(f"{args.output}: {length} native bytes, SHA-256 {digest}")


if __name__ == "__main__":
    main()
