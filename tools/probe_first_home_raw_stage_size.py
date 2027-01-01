"""Build one guarded stage against 41 host-seeded raw carriers, without running it.

This exposes code-size and Archive-guard limits before any full guest trial.
The fixture is NON-BOOTABLE: its E wrapper calls erased callback bytes. Never
cold-boot it, send it to hardware, or treat its reset as a record-count result.
"""

from __future__ import annotations

import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build_combined_checkpoint_journal import _build_record, _token, binding, SLOTS_AT
from build_combined_hook_stages import build as build_stages
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from validate_combined_hook_install_guest import HOOK, HOOK_DATA_SHA256, HOOK_HEADER_SHA256, sha
from validate_combined_journal_archive_guest import INNER_AT, os_record
from validate_combined_journal_single_entry_guest import combined_payload
from validate_first_home_raw_three_guest import names_for, seeded_source
from validate_raw_combined_three_stage_guest import append, carrier, scoped_layout


def main() -> None:
    source = SOURCE.read_bytes()
    hook_data = (HOOK / "GCFIXC.data.bin").read_bytes()
    hook_header = (HOOK / "GCFIXC.header.bin").read_bytes()
    if (sha(source), sha(hook_data), sha(hook_header)) != (
            SOURCE_SHA256, HOOK_DATA_SHA256, HOOK_HEADER_SHA256):
        raise RuntimeError("pinned source or hook bytes differ")
    output = Path(tempfile.mkdtemp(prefix="first-home-raw-stage-size-", dir=ROOT / ".build"))
    (output / "NON_BOOTABLE_DO_NOT_RUN.txt").write_text(
        "Compile-only flash: E callback is erased. The first-Home wrapper "
        "would call invalid bytes. Never boot or transfer this fixture.\n")
    flash, _, _, _ = seeded_source(output / "seed", source, stages=41)
    image = bytearray(flash)
    free = entries(image)[-1].data - 44
    for name in names_for(41):
        data, header, _ = carrier(name, b"\xff" * 3000)
        free = append(image, free, data, header)
    inner, inner_header = _build_record(b"\xff" * 32, 43)
    wrapped, header = os_record(inner, inner_header)
    journal_data = free - len(wrapped)
    append(image, free, wrapped, header)
    flash = bytes(image)
    (output / "host-seeded.flash").write_bytes(flash)
    layout = scoped_layout(flash, journal_data, names_for(41))
    manifest = build_stages(output / "stages", flash, hook_data, hook_header,
                            layout, compact_header_loop=True)
    digest, _ = binding(manifest, hook_data, hook_header)
    journal = next(row for row in entries(flash) if row.name == "EVJOUR")
    slot_at = journal_data + INNER_AT + SLOTS_AT
    stage_dir = output / "combined0"
    stage_dir.mkdir()
    payload = combined_payload(stage_dir, Path(manifest["stages"][0]["source"]),
                               slot_at, _token(digest, 0), journal.header,
                               journal_data, digest)
    result = {"scope": "host-only NON-BOOTABLE 41-carrier stage0 size; no guest or hardware",
              "bootable": False, "erased_first_home_callback": True,
              "archive_records": len(entries(flash)), "carrier_count": 41,
              "stage0_payload_bytes": len(payload),
              "compact_header_loop": True,
              "fits_4096_scratch": len(payload) <= 4096,
              "carrier_source_ceiling": 16500,
              "journal_data": f"0x{journal_data:08x}", "output": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
