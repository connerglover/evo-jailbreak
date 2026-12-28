"""Validate the RAM-list Archive inventory on disposable post-SmartPad flash."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile

from audit_launcher_registry import ROOT, audit
from build_archive_inventory import build
from decode_archive_inventory import decode
from validate_archive_wrap import KEYS, run


def fnv(data: bytes) -> int:
    value = 2166136261
    for byte in data:
        value = ((value ^ byte) * 16777619) & 0xffffffff
    return value


def expected_inventory(flash: bytes) -> tuple[int, int, int]:
    values = [0x455649, 12, 0]
    cursor = 0xFFFFD4
    for _ in range(12):
        header = flash[16 + cursor:16 + cursor + 44]
        if header[:4] != b"2TE#" or header[4] != 255:
            raise RuntimeError("source fixture does not have twelve live headers")
        length, kind = struct.unpack_from("<II", header, 16)[0], \
                       struct.unpack_from("<I", header, 12)[0]
        fingerprint = fnv(header)
        values.extend((cursor, length, kind, 255,
                       fingerprint & 65535, fingerprint >> 16))
        cursor -= ((length + 3) & ~3) + 44
    if cursor != 16529216:
        raise RuntimeError("source fixture differs from physical free address")
    values[2] = cursor
    raw = b"".join(value.to_bytes(3, "little") for value in values)
    return 12, cursor, fnv(raw)


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / ".build/inventory-target/release/evo-jailbreak.exe"
    fixture = ROOT / ".build/smartpad-reinstall-9lnbizzd/working.flash"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="archive-inventory-", dir=ROOT / ".build"))
    program = output / "ARCHINV.py"
    build(program)
    if program.read_bytes() != (ROOT / "deliver/ArchiveInventory.py").read_bytes():
        raise RuntimeError("delivered inventory differs from rebuilt program")
    flash = output / "working.flash"
    shutil.copyfile(fixture, flash)
    before = flash.read_bytes()
    count, next_header, expected_fnv = expected_inventory(before)
    sent = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(program), "ARCHINV", str(sent))
    after_send = flash.read_bytes()
    if after_send[16 + 0x380000:16 + 0x1000000] != \
            before[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError("sending the inventory changed signed images or Archive")
    run_state = output / "run.state"
    report = run(output / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--save-state", str(run_state),
                 "--screenshot", str(output / "screen.png"))
    if ("resets: 0 " not in report or
            flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
            before[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("inventory execution reset or changed signed images/Archive")
    exported = output / "EVIAB.8xl2"
    run(output / "export.txt", str(sender), str(bundle), str(flash),
        str(exported), "EVIAB", str(run_state), "--list-export-from-state")
    if flash.read_bytes()[16 + 0x380000:16 + 0x1000000] != \
            before[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError("inventory export changed signed images or Archive")
    result = decode(exported, count, expected_fnv)
    if (result["record_count"] != count or
            int(result["next_header_vma"], 16) != next_header):
        raise RuntimeError("exported inventory disagrees with Archive fixture")
    summary = {"delivered_program_sha256": hashlib.sha256(program.read_bytes()).hexdigest(),
               "record_count": count, "next_header_vma": result["next_header_vma"],
               "inventory_fnv1a32": result["inventory_fnv1a32"],
               "exported_list_sha256": result["source"]["file_sha256"],
               "archive_and_signed_images_unchanged": True,
               "scope": "synthetic twelve-record emulator layout; no hardware run",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
