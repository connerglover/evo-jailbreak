"""Validate the 16-record Archive hash probe and verifier in the emulator."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile

from audit_launcher_registry import ROOT, audit
from build_stage0_status import fnv
from validate_archive_wrap import KEYS, run
from verify_icon_data_hashes import verify


def expected(flash: bytes) -> tuple[list[int], int, int]:
    cursor = 0x00FFFFD4
    hashes = []
    for _ in range(16):
        header = flash[16 + cursor:16 + cursor + 44]
        if header[:4] != b"2TE#" or header[4] != 255:
            raise RuntimeError("emulator Archive header chain changed")
        length = struct.unpack_from("<I", header, 16)[0]
        start = cursor - ((length + 3) & ~3)
        hashes.append(fnv(flash[16 + start + 8:16 + start + length]))
        cursor = start - 44
    values = [0x455648, 16, cursor]
    for value in hashes:
        values.extend((value & 65535, value >> 16))
    digest = fnv(b"".join(value.to_bytes(3, "little") for value in values))
    return hashes, cursor, digest


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli = target / "evo-cli.exe"
    sender = ROOT / ".build/inventory-target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="icon-data-hashes-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(ROOT / ".build/stacked-original-app-208wpwd9/working.flash", flash)
    before = flash.read_bytes()
    hashes, cursor, digest = expected(before)
    if cursor != 0x00FC1290:
        raise RuntimeError("completed icon Archive next header changed")
    prior = {"record_count": 14, "next_header_vma": "0x00fc24e8",
             "all_ten_saved_user_records_match_current_flash_payloads": True,
             "both_smartpad_and_both_evocolor_records_match_delivered_payloads": True,
             "records": [{"name": f"synthetic-{i}", "payload_fnv1a32": f"0x{value:08x}"}
                         for i, value in enumerate(hashes[:14])]}
    prior_file = output / "synthetic-prior.json"
    prior_file.write_text(json.dumps(prior), encoding="utf-8")
    program = ROOT / "deliver/ArchiveDataHashes.py"
    sent = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(program), "ARCHHASH", str(sent))
    if flash.read_bytes()[16 + 0x380000:16 + 0x1000000] != \
            before[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError("hash probe transfer changed Archive or signed images")
    state = output / "run.state"
    report = run(output / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--save-state", str(state), "--screenshot", str(output / "screen.png"))
    if ("resets: 0 " not in report or
            flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
            before[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("hash probe reset or changed Archive or signed images")
    export = output / "EVHAA.8xl2"
    run(output / "export.txt", str(sender), str(bundle), str(flash),
        str(export), "EVHAA", str(state), "--list-export-from-state")
    verified = verify(export, digest, prior_file)
    if [item["payload_fnv1a32"] for item in verified["records"]] != \
            [f"0x{value:08x}" for value in hashes]:
        raise RuntimeError("guest data hashes differ from emulator Archive")
    summary = {"record_count": 16, "next_header_vma": verified["next_header_vma"],
               "expected_list_fnv1a32": verified["data_hash_list_fnv1a32"],
               "guest_hashes_match_all_synthetic_records": True,
               "archive_and_signed_images_unchanged": True,
               "scope": "completed synthetic icon upgrade; no physical data read",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
