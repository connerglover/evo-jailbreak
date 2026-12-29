"""Package 256-byte replacement data stages after physical GB0 completed.

The original GB1 is still a valid 1,024-byte stage, but it cleared RAM on the
calculator before printing a result. These shorter guarded stages cover the
same GCFIXB data. The final header/retirement stages remain unchanged.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT
from build_gc_boot_record import build as build_record
from build_gc_home_fix15 import PHYSICAL_ORDER
from build_segmented_app_installer import fnv1a, make_stage


START = 0x00FBE8BC
BLOCK = 256
ORIGINAL = ROOT / "deliver/GcHomeFix15/manifest.json"


def package(output: Path) -> dict:
    original = json.loads(ORIGINAL.read_text(encoding="utf-8"))
    if (original["new_data_vma"] != f"0x{START:08x}" or
            original["old_record_fnv1a32"] != "0x13123db4"):
        raise RuntimeError("original GCFIXB package is not the pinned layout")
    scratch = Path(tempfile.mkdtemp(prefix="gc-home-fix15-small-",
                                    dir=ROOT / ".build"))
    data, _, _ = build_record(scratch / "record", runner=True, restore_15=True)
    data = bytearray(data)
    data[20:28] = b"GCFIXB\0\0"
    data = bytes(data)
    if (len(data) != 4096 or
            hashlib.sha256(data).hexdigest() != original["new_data_sha256"]):
        raise RuntimeError("rebuilt GCFIXB data differs from installed candidate")
    output.mkdir(parents=True, exist_ok=True)
    stages = []
    old_span = ((PHYSICAL_ORDER.old_header - 4096, 4140,
                 PHYSICAL_ORDER.old_record_fnv),)
    for offset in range(1024, len(data), BLOCK):
        block = offset // 1024
        part = (offset % 1024) // BLOCK
        name = f"GB{block}{chr(ord('A') + part)}.py"
        generated = make_stage(
            scratch, offset // BLOCK, "data", START + offset,
            data[offset:offset + BLOCK],
            preflight=(START, offset, fnv1a(data[:offset])),
            required_headers=PHYSICAL_ORDER.required_headers,
            required_spans=old_span)
        destination = output / name
        source = Path(generated["program"])
        if destination.exists():
            if destination.read_bytes() != source.read_bytes():
                raise RuntimeError(f"existing {name} differs from rebuild")
        else:
            shutil.copyfile(source, destination)
        generated["program"] = str(destination.relative_to(ROOT))
        generated["offset"] = offset
        stages.append(generated)
    result = {
        "layout": original["layout"],
        "old_record_fnv1a32": original["old_record_fnv1a32"],
        "new_data_vma": original["new_data_vma"],
        "new_data_sha256": original["new_data_sha256"],
        "prerequisite": "GB0 complete; GB1 through GB3 target bytes erased",
        "stages": stages,
        "next_stages": [original["stages"][index]
                        for index in (4, 5, 6)],
        "scope": "emulator candidate; physical stages require individual checks",
    }
    (output / "manifest.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path,
                        default=ROOT / "deliver/GcHomeFix15Small")
    args = parser.parse_args()
    print(json.dumps(package(args.output_dir), indent=2))
