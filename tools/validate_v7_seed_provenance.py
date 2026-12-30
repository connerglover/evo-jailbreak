"""Measure which v7 seed bytes are absent from a provisioned stock OS image.

The stock flash is created under ignored .build from the authorized local OS
bundle. This tool does not open USB or change any seed or emulator source file.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from rebuild_resident_v6 import SOURCE_SHA256, DONOR_SHA256


SOURCE = ROOT / ".build/resident-gc-final-gc-8sz93dfm/working.flash"
DONOR = ROOT / ".build/two-stage-gc-restart-ezbusdwh/compacted.flash"
BUNDLE = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
CLI = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
ARCHIVE_START = 0x680000
ARCHIVE_END = 0x1000000
SIGNED_START = 0x380000
SIGNED_END = ARCHIVE_START


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def active_records(image: bytes) -> list[dict]:
    return [{"name": item.name, "type_id": item.type_id,
             "length": item.length}
            for item in entries(image) if item.status == 255]


def main() -> None:
    source, donor = SOURCE.read_bytes(), DONOR.read_bytes()
    if (digest(source) != SOURCE_SHA256 or digest(donor) != DONOR_SHA256 or
            len(source) != len(donor) or len(source) < 16 + ARCHIVE_END):
        raise RuntimeError("pinned v7 source or donor flash differs")
    audit(BUNDLE)
    output = Path(tempfile.mkdtemp(prefix="v7-seed-provenance-", dir=ROOT / ".build"))
    stock_path = output / "stock.flash"
    subprocess.run([str(CLI), "provision", str(BUNDLE), "--flash-file", str(stock_path)],
                   check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    stock = stock_path.read_bytes()
    if len(stock) != len(source) or stock[16 + SIGNED_START:16 + SIGNED_END] != \
            source[16 + SIGNED_START:16 + SIGNED_END] or \
            stock[16 + SIGNED_START:16 + SIGNED_END] != \
            donor[16 + SIGNED_START:16 + SIGNED_END]:
        raise RuntimeError("stock and seed signed images differ")
    stock_active, source_active, donor_active = (active_records(image) for image in
                                                 (stock, source, donor))
    if (stock_active or len(source_active) != 14 or
            not any(row["name"] == "GCFIXB" and row["length"] == 4096
                    for row in source_active) or
            not any(row["name"] == "GCFIXB" and row["length"] == 12288
                    for row in donor_active)):
        raise RuntimeError("stock or seed Archive inventory differs")
    missing_from_stock = sum(a != b for a, b in zip(
        stock[16 + ARCHIVE_START:16 + ARCHIVE_END],
        source[16 + ARCHIVE_START:16 + ARCHIVE_END], strict=True))
    if missing_from_stock < 100000:
        raise RuntimeError("source Archive unexpectedly resembles stock")
    tracked = subprocess.run(["git", "ls-files", "--",
                              ".build/hardware-archive-export-2026-12-28",
                              ".build/hardware-archive-inventory-2026-12-28",
                              ".build/resident-gc-final-gc-8sz93dfm",
                              ".build/two-stage-gc-restart-ezbusdwh"],
                             cwd=ROOT, check=True, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True).stdout.strip()
    if tracked:
        raise RuntimeError("measured Archive inputs unexpectedly tracked")
    result = {
        "stock_archive_records": len(stock_active),
        "source_archive_records": source_active,
        "donor_archive_records": len(donor_active),
        "source_archive_bytes_different_from_stock": missing_from_stock,
        "signed_images_match_stock": True,
        "device_export_and_seed_fixtures_tracked": False,
        "scope": "disposable stock provisioning and pinned local seeds only; no USB",
        "evidence_dir": str(output),
    }
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                        encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
