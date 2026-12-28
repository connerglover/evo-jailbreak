"""Validate the 14-record hash probe against a completed emulator install."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile

from audit_launcher_registry import ROOT, audit
from build_stage0_status import expected_holder, fnv
from decode_archive_data_hashes import decode
from validate_archive_wrap import KEYS, run
from verify_postinstall_data_hashes import boot_data


def expected(flash: bytes) -> tuple[list[int], int, int]:
    cursor = 0x00FFFFD4
    hashes = []
    for _ in range(14):
        header = flash[16 + cursor:16 + cursor + 44]
        if header[:4] != b"2TE#" or header[4] != 255:
            raise RuntimeError("completed emulator Archive chain changed")
        length = struct.unpack_from("<I", header, 16)[0]
        start = cursor - ((length + 3) & ~3)
        hashes.append(fnv(flash[16 + start + 8:16 + start + length]))
        cursor = start - 44
    values = [0x455648, 14, cursor]
    for value in hashes:
        values.extend((value & 65535, value >> 16))
    digest = fnv(b"".join(value.to_bytes(3, "little") for value in values))
    return hashes, cursor, digest


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / ".build/inventory-target/release/evo-jailbreak.exe"
    source = ROOT / ".build/stacked-original-app-g8bzh95o/color.flash"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="postinstall-data-hashes-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(source, flash)
    before = flash.read_bytes()
    hashes, cursor, digest = expected(before)
    if (cursor != 0x00FC24E8 or
            hashes[12] != fnv(expected_holder()[8:]) or
            hashes[13] != fnv(boot_data(ROOT / "deliver/EVCOL2.py")[8:])):
        raise RuntimeError("completed emulator App records differ from delivered bytes")
    program = ROOT / "deliver/ArchiveDataHashes.py"
    sent = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(program), "ARCHHASH", str(sent))
    if flash.read_bytes()[16 + 0x380000:16 + 0x1000000] != before[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError("hash probe transfer changed signed images or Archive")
    state = output / "run.state"
    report = run(output / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--save-state", str(state), "--screenshot", str(output / "screen.png"))
    if ("resets: 0 " not in report or
            flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
            before[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("hash probe reset or changed signed images/Archive")
    exported = output / "EVHAA.8xl2"
    run(output / "export.txt", str(sender), str(bundle), str(flash),
        str(exported), "EVHAA", str(state), "--list-export-from-state")
    decoded = decode(exported, 14, digest)
    if decoded["record_payload_fnv1a32"] != [f"0x{value:08x}" for value in hashes]:
        raise RuntimeError("guest data hashes differ from emulator flash bytes")
    result = {"record_count": 14, "next_header_vma": decoded["next_header_vma"],
              "expected_list_fnv1a32": decoded["list_fnv1a32"],
              "new_app_payloads_match_delivered_bytes": True,
              "guest_hashes_match_all_records": True,
              "archive_and_signed_images_unchanged": True,
              "scope": "completed synthetic EvoColor plus SmartPad emulator flash; no physical result",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
