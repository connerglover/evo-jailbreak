"""Rebuild the remaining D stages from audited GD17 for disposable migration.

This generator emits no physical controller or port command. The original
physical calculator state is represented only by a pinned guest flash and a
separately reviewed physical GD17 certificate.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build_gc_fix14 import Layout, retire_source
from build_segmented_app_installer import fnv1a, make_stage
from rebuild_resident_v6 import (repairable_data_stages, repairable_magic_stage,
                                 repairable_retirement)
from validate_archive_wrap import run
from validate_v7_physical_order_dual_migration import (SIGNED,
                                                       preserved_user_records)
import run_resident_v7_usb as v7
import run_v7_after_gd12_offline as offline


SOURCE = ROOT / ".build/gd17-entry-guest-pw4brk2j/success/evidence/working.flash"
SOURCE_SHA = "28274b84159d28c74996c81b8ff4368f1b5bb5624fea705041bf622bd40f4174"
PHYSICAL_GD17 = ROOT / ".build/usb-control/v7-data-after-gd12-2026-12-30-a/GD17/boundary.json"
PHYSICAL_GD17_SHA = "5af47b8860b2613e9386404ccc94710044570750699c1c52a8c8ac3861916570"
GD14 = ROOT / ".build/gd14-entry-guest-m0bhmmb3/success/evidence/working.flash"
DATA_START = 0x00FBD8E8
HEADER = 0x00FC08E8
FIRST = 18
DATA_LAST = 42


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def checked_inputs() -> tuple[bytes, bytes, bytes, dict]:
    original = SOURCE.read_bytes()
    source14 = GD14.read_bytes()
    package = v7.package()
    official = package["stages"]
    physical = offline.reviewed_parent(18)
    data = (v7.PACKAGE / "GCFIXD.data.bin").read_bytes()
    header = (v7.PACKAGE / "GCFIXD.header.bin").read_bytes()
    old = [e for e in entries(original)
           if e.name == "GCFIXB" and e.status == 255 and e.length == 4096]
    if (digest(original) != SOURCE_SHA or digest(PHYSICAL_GD17.read_bytes()) !=
            PHYSICAL_GD17_SHA or physical["sha256"] != PHYSICAL_GD17_SHA or
            len(entries(original)) != 14 or len(old) != 1 or
            len(preserved_user_records(original)) != 13 or
            preserved_user_records(original) != preserved_user_records(source14) or
            old[0].data - 44 != HEADER or len(data) != 12288 or len(header) != 44 or
            original[16 + DATA_START:16 + DATA_START + FIRST * 256] !=
            data[:FIRST * 256] or
            original[16 + DATA_START + FIRST * 256:16 + HEADER + 44] !=
            b"\xff" * (12288 - FIRST * 256 + 44) or
            original[SIGNED] != source14[SIGNED] or
            official["target_data_sha256"] != digest(data) or
            official["target_header_sha256"] != digest(header)):
        raise RuntimeError("GD17 guest, reviewed physical parent, or v7 package changed")
    return original, data, header, package


def build(output: Path) -> dict:
    if output.exists():
        raise RuntimeError("choose a new output folder")
    source, data, header, package = checked_inputs()
    output.mkdir(parents=True)
    old = next(e for e in entries(source)
               if e.name == "GCFIXB" and e.status == 255 and e.length == 4096)
    old_record = source[16 + old.data:16 + old.header + 44]
    old_span = (old.data, len(old_record), fnv1a(old_record))
    keys = tuple((e.header, fnv1a(source[16 + e.header:16 + e.header + 44]))
                 for e in entries(source)
                 if e.name in ("APPIMG", "EVCAPP", "ICOAPP") and e.status == 255)
    if len(keys) != 3:
        raise RuntimeError("three App headers required")
    stages = []
    official_stages = package["by_index"]
    for index in range(FIRST, 48):
        part = data[index * 256:(index + 1) * 256]
        if part == b"\xff" * 256:
            if index in official_stages:
                raise RuntimeError(f"erased GD{index:02d} has an official writer")
            continue
        if index not in official_stages:
            raise RuntimeError(f"non-erased GD{index:02d} lacks an official writer")
        stages.append(make_stage(output, index, "data", DATA_START + index * 256,
                                 part,
                                 preflight=(DATA_START, index * 256,
                                            fnv1a(data[:index * 256])),
                                 required_headers=keys,
                                 required_spans=(old_span,)))
    stages.append(make_stage(output, 48, "header-tail", HEADER + 4,
                             header[4:], preflight=(DATA_START, 12288, fnv1a(data)),
                             required_headers=keys, required_spans=(old_span,)))
    stages.append(make_stage(output, 49, "header-magic", HEADER, header[:4],
                             preflight=(DATA_START, 12332,
                                        fnv1a(data + b"\xff" * 4 + header[4:])),
                             required_headers=keys, required_spans=(old_span,)))
    layout = Layout(free_header=HEADER, old_header=old.header,
                    old_record_fnv=old_span[2], required_headers=keys,
                    old_name="GCFIXB", new_name="GCFIXD")
    retire = retire_source(DATA_START, fnv1a(data), layout,
                           new_data_size=12288,
                           extra_required_spans=((DATA_START, 12332,
                                                  fnv1a(data + header)),))
    erased = f"0x{fnv1a(b'\xff' * 44):08x}"
    if retire.count(erased) != 1:
        raise RuntimeError("retire guard template changed")
    retire = retire.replace(erased, f"0x{fnv1a(header):08x}")
    retire_source_file = output / "stage-50-retire.S"
    retire_program = output / "stage-50-retire.py"
    retire_source_file.write_text(retire, encoding="utf-8")
    run(output / "stage-50-build.txt", "python", str(ROOT / "tools/build.py"),
        str(retire_source_file), "--output", str(retire_program))
    stages.append({"index": 50, "label": "retire-old-GCFIXB",
                   "target_vma": f"0x{old.header + 4:08x}", "bytes": 1,
                   "program": str(retire_program),
                   "program_sha256": digest(retire_program.read_bytes())})
    (output / "GCFIXD.data.bin").write_bytes(data)
    (output / "GCFIXD.header.bin").write_bytes(header)
    candidate = {"source_flash_sha256": SOURCE_SHA,
                 "source_record_fnv": f"0x{old_span[2]:08x}",
                 "target_name": "GCFIXD", "target_data_vma": DATA_START,
                 "target_header_vma": HEADER,
                 "target_data_sha256": digest(data),
                 "target_header_sha256": digest(header),
                 "stages": stages}
    repairable_data_stages(output, candidate)
    repairable_retirement(output, candidate)
    repairable_magic_stage(output, candidate)
    compared = {}
    for stage in stages:
        official_stage = official_stages.get(stage["index"])
        if (official_stage is None or stage["label"] != official_stage["label"] or
                stage["target_vma"] != official_stage["target_vma"] or
                stage["program_sha256"] != official_stage["program_sha256"]):
            raise RuntimeError(f"rebuilt GD{stage['index']:02d} differs from frozen v7 writer")
        compared[str(stage["index"])] = stage["program_sha256"]
    result = {"source_sha256": SOURCE_SHA,
              "reviewed_GD17_boundary_sha256": PHYSICAL_GD17_SHA,
              "original_user_records": 13,
              "source_record_count": 14,
              "existing_GD00_GD17_bytes": FIRST * 256,
              "remaining_stage_count": len(stages),
              "stage_indices": [s["index"] for s in stages],
              "all_rebuilt_writers_match_frozen_package": True,
              "writer_sha256": compared,
              "scope": "source-derived disposable guest package; no physical controller"}
    (output / "migration-index.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.output_dir), indent=2))
