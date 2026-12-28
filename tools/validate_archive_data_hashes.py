"""Check guest Archive payload hashes and EVHAA export on disposable flash."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile

from audit_launcher_registry import ROOT, audit
from build_archive_data_hashes import build
from decode_archive_data_hashes import decode
from validate_archive_wrap import KEYS, run


def fnv(data: bytes) -> int:
    value = 2166136261
    for byte in data:
        value = ((value ^ byte) * 16777619) & 0xffffffff
    return value


def expected(flash: bytes) -> tuple[list[int], int, int]:
    cursor = 0xFFFFD4
    hashes = []
    for _ in range(12):
        header = flash[16 + cursor:16 + cursor + 44]
        if header[:4] != b"2TE#" or header[4] != 255:
            raise RuntimeError("source fixture has a non-live Archive header")
        length = struct.unpack_from("<I", header, 16)[0]
        data_start = cursor - ((length + 3) & ~3)
        hashes.append(fnv(flash[16 + data_start + 8:16 + data_start + length]))
        cursor = data_start - 44
    values = [0x455648, 12, cursor]
    for value in hashes:
        values.extend((value & 65535, value >> 16))
    digest = fnv(b"".join(value.to_bytes(3, "little") for value in values))
    return hashes, cursor, digest


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / ".build/inventory-target/release/evo-jailbreak.exe"
    fixture = ROOT / ".build/smartpad-reinstall-9lnbizzd/working.flash"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="archive-data-hashes-", dir=ROOT / ".build"))
    program = output / "ARCHHASH.py"
    build(program)
    if program.read_bytes() != (ROOT / "deliver/ArchiveDataHashes.py").read_bytes():
        raise RuntimeError("delivered hash probe differs from rebuilt output")
    flash = output / "working.flash"
    shutil.copyfile(fixture, flash)
    before = flash.read_bytes()
    hashes, cursor, digest = expected(before)
    if cursor != 16529216:
        raise RuntimeError("source fixture has an unexpected free address")
    sent = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(program), "ARCHHASH", str(sent))
    if flash.read_bytes()[16 + 0x380000:16 + 0x1000000] != \
            before[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError("sending hash probe changed signed images or Archive")
    state = output / "run.state"
    report = run(output / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--save-state", str(state),
                 "--screenshot", str(output / "screen.png"))
    if ("resets: 0 " not in report or
            flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
            before[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("hash probe reset or changed signed images/Archive")
    exported = output / "EVHAA.8xl2"
    run(output / "export.txt", str(sender), str(bundle), str(flash),
        str(exported), "EVHAA", str(state), "--list-export-from-state")
    if flash.read_bytes()[16 + 0x380000:16 + 0x1000000] != \
            before[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError("hash list export changed signed images or Archive")
    result = decode(exported, 12, digest)
    if (result["next_header_vma"] != "0x00fc3740" or
            result["record_payload_fnv1a32"] != [f"0x{value:08x}" for value in hashes]):
        raise RuntimeError("guest data hashes differ from flash bytes")
    summary = {"delivered_program_sha256": hashlib.sha256(program.read_bytes()).hexdigest(),
               "record_count": 12, "next_header_vma": result["next_header_vma"],
               "list_fnv1a32": result["list_fnv1a32"],
               "guest_hashes_match_all_twelve_archive_payloads": True,
               "archive_and_signed_images_unchanged": True,
               "scope": "synthetic post-SmartPad emulator layout; no hardware run",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
