"""Audit the complete GD17 -> original D -> successor E guest flash chain."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build_v7_gd17_dual_migration import (SOURCE, SOURCE_SHA, FIRST, DATA_START,
                                          HEADER, digest)
from validate_v7_physical_dual_rebound import E_DATA, E_HEADER
from validate_v7_physical_order_dual_migration import SIGNED, preserved_user_records


PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)
REBIND = ROOT / ".build/v7-physical-E-rebound-96xbmcve"
ORIGINAL = ROOT / ".build/v7-gd17-dual-migration-a"


def one(image: bytes, name: str, status: int, length: int):
    found = [e for e in entries(image)
             if e.name == name and e.status == status and e.length == length]
    if len(found) != 1:
        raise RuntimeError(f"expected one {name} status {status} length {length}")
    return found[0]


def main() -> dict:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--completed-d", type=Path, required=True)
    parser.add_argument("--installed-e", type=Path, required=True)
    args = parser.parse_args()
    source = SOURCE.read_bytes()
    d_image = args.completed_d.read_bytes()
    e_image = args.installed_e.read_bytes()
    expected_d = (REBIND / "old-completed.flash").read_bytes()
    expected_e_data = (REBIND / "candidate/GCFIXE.data.bin").read_bytes()
    expected_e_header = (REBIND / "candidate/GCFIXE.header.bin").read_bytes()
    original_data = (ORIGINAL / "GCFIXD.data.bin").read_bytes()
    original_header = (ORIGINAL / "GCFIXD.header.bin").read_bytes()
    if digest(source) != SOURCE_SHA or len(entries(source)) != 14:
        raise RuntimeError("pinned GD17 source changed")
    if (len(entries(d_image)) != 15 or len(entries(e_image)) != 16 or
            d_image[PERSISTENT] != expected_d[PERSISTENT] or
            e_image[SIGNED] != source[SIGNED] or
            d_image[SIGNED] != source[SIGNED] or
            preserved_user_records(d_image) != preserved_user_records(source) or
            preserved_user_records(e_image) != preserved_user_records(source)):
        raise RuntimeError("chain changed signed bytes, user records, or completed D")
    old_d = one(d_image, "GCFIXD", 255, 12288)
    new_d = one(e_image, "GCFIXD", 255, 12288)
    new_e = one(e_image, "GCFIXE", 255, 12288)
    one(d_image, "GCFIXB", 0, 4096)
    one(e_image, "GCFIXB", 0, 4096)
    if (old_d.data != DATA_START or old_d.header != HEADER or
            new_d.data != DATA_START or new_d.header != HEADER or
            new_e.data != E_DATA or new_e.header != E_HEADER or
            d_image[16 + DATA_START:16 + HEADER] != original_data or
            d_image[16 + HEADER:16 + HEADER + 44] != original_header or
            e_image[16 + DATA_START:16 + HEADER + 44] !=
            d_image[16 + DATA_START:16 + HEADER + 44] or
            e_image[16 + E_DATA:16 + E_HEADER] != expected_e_data or
            e_image[16 + E_HEADER:16 + E_HEADER + 44] != expected_e_header or
            e_image[16 + DATA_START:16 + DATA_START + FIRST * 256] !=
            source[16 + DATA_START:16 + DATA_START + FIRST * 256]):
        raise RuntimeError("old staged bytes or E successor differ from source builds")
    first_e = json.loads((REBIND / "guest-stages/manifest.json").read_text())
    chained_e = json.loads((REBIND / "guest-stages-gd17-chain/manifest.json").read_text())
    stage_ids = lambda manifest: [(item["index"], item["program_sha256"])
                                  for item in manifest["stages"]]
    if stage_ids(first_e) != stage_ids(chained_e):
        raise RuntimeError("E guest stage package changed when rebound to completed D")
    output = args.installed_e.parent / "gd17-dual-chain.json"
    result = {"source_GD17_sha256": SOURCE_SHA,
              "guest_completed_D_sha256": digest(d_image),
              "guest_installed_E_sha256": digest(e_image),
              "record_counts": [14, 15, 16],
              "user_records_preserved": 13,
              "original_GD00_GD17_bytes_preserved": FIRST * 256,
              "old_D_full_record_preserved_through_E_append": True,
              "E_44_writer_hashes_equal_source_build": True,
              "signed_images_preserved": True,
              "scope": "read-only audit of disposable guest images; no physical flash dump"}
    output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    main()
