"""Measure a two-record v7 migration layout without changing flash.

The first 12 KiB record would occupy today's GCFIXD target. A later 12 KiB
record would be placed directly below it. This verifies only source capacity
and the current manifest bindings, not a buildable early hook or installer.
"""

from __future__ import annotations

import json
from pathlib import Path

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build_resident_v7 import SOURCE_SHA256, digest, verify


SOURCE = ROOT / ".build/resident-gc-final-gc-8sz93dfm/working.flash"
BUILD = ROOT / ".build/resident-v7-source-a"
DATA_BYTES = 12288
HEADER_BYTES = 44
ERASED = 255


def main() -> None:
    verify(BUILD)
    image = SOURCE.read_bytes()
    if digest(image) != SOURCE_SHA256:
        raise RuntimeError("pinned 14-record source flash differs")
    manifest = json.loads((BUILD / "candidate/manifest.json").read_text())
    wrappers = json.loads((BUILD / "wrappers/manifest.json").read_text())
    old = [entry for entry in entries(image)
           if entry.name == "GCFIXB" and entry.status == 255 and entry.length == 4096]
    if len(old) != 1:
        raise RuntimeError("source has no unique active 4 KiB GCFIXB")
    old = old[0]
    first_data = manifest["target_data_vma"]
    first_header = manifest["target_header_vma"]
    if (first_header - first_data != DATA_BYTES or
            old.data - first_header != HEADER_BYTES or
            manifest["target_name"] != "GCFIXD"):
        raise RuntimeError("source record and v7 target are not adjacent")
    early_data, early_header = first_data, first_header
    final_header = early_data - HEADER_BYTES
    final_data = final_header - DATA_BYTES
    if final_data < 0x00680000:
        raise RuntimeError("rebased target is outside the Archive area")
    for start, end in ((early_data, old.data), (final_data, early_data)):
        if image[16 + start:16 + end] != bytes([ERASED]) * (end - start):
            raise RuntimeError(f"source span 0x{start:08x}..0x{end:08x} is occupied")
    data = (BUILD / "candidate/GCFIXD.data.bin").read_bytes()
    header = (BUILD / "candidate/GCFIXD.header.bin").read_bytes()
    if (len(data) != DATA_BYTES or len(header) != HEADER_BYTES or
            digest(data) != manifest["target_data_sha256"] or
            digest(header) != manifest["target_header_sha256"]):
        raise RuntimeError("pinned v7 record differs")
    stages = manifest["stages"]
    data_stages = [row for row in stages if row["label"] == "data"]
    nonempty = sum(data[at:at + 256] != bytes([ERASED]) * 256
                   for at in range(0, DATA_BYTES, 256))
    if (len(stages) != 41 or len(data_stages) != nonempty or
            {row["index"] for row in stages if row["label"] != "data"} != {48, 49, 50}):
        raise RuntimeError("stage layout changed")
    for row in data_stages:
        if int(row["target_vma"], 16) != first_data + row["index"] * 256:
            raise RuntimeError("data stage target changed")
    if (wrappers["source_hook_data_sha256"] != digest(data) or
            wrappers["source_hook_header_sha256"] != digest(header) or
            wrappers["transfer_order"] != ["EVCKPA", "EVSB", "EVSC", "EVSD", "EVSA"]):
        raise RuntimeError("follow-up wrappers are not bound to this hook")
    result = {
        "source_sha256": digest(image),
        "old_GCFIXB_data_vma": f"0x{old.data:08x}",
        "old_GCFIXB_header_vma": f"0x{old.header:08x}",
        "current_target_data_vma": f"0x{first_data:08x}",
        "current_target_header_vma": f"0x{first_header:08x}",
        "hypothetical_early_data_vma": f"0x{early_data:08x}",
        "hypothetical_early_header_vma": f"0x{early_header:08x}",
        "rebased_final_data_vma": f"0x{final_data:08x}",
        "rebased_final_header_vma": f"0x{final_header:08x}",
        "target_shift_bytes": first_data - final_data,
        "erased_bytes_for_two_records": (old.data - final_data),
        "existing_data_stages": len(data_stages),
        "existing_header_and_retire_stages": len(stages) - len(data_stages),
        "existing_stage_python_bytes": sum(Path(row["program"]).stat().st_size
                                           for row in stages),
        "existing_wrapper_bytes": sum(Path(row["wrapper"]).stat().st_size
                                      for row in wrappers["records"]),
        "scope": "pinned disposable source only; no early hook, physical image, or transfer",
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
