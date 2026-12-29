"""Build guarded guest stages for the emulator GCFIXB-to-GCFIXC trial.

The source fixture has an active GCFIXB and one EVCKPA checkpoint below it.
This package is tied to that exact disposable emulator layout. It is not a
hardware installer and must not be transferred to a calculator.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct

from audit_launcher_registry import ROOT
from build_checkpoint_append_probe import FIXTURE_MANIFEST
from build_gc_boot_record import build as build_record
from build_gc_fix14 import Layout, retire_source
from build_segmented_app_installer import fnv1a, make_stage
from probe_current_icon_gc import records
from validate_archive_chain import host_chain
from validate_archive_wrap import run


OLD_HEADER = 16513212
CHECKPOINT_HEADER = 16509072
FREE_HEADER = 16508904
OLD_LENGTH = 4096
NEW_LENGTH = 6144
BLOCK = 256
OLD_RECORD_FNV = 0x3B3F6DA3
CHECKPOINT_RECORD_FNV = 0xA005E482


def build(source_flash: Path, output: Path) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    image = source_flash.resolve().read_bytes()
    present = records(image)
    old, checkpoint = present["GCFIXB"], present["EVCKPA"]
    if (host_chain(image) != (17, 15, FREE_HEADER) or
            old != {"header": OLD_HEADER, "data": OLD_HEADER - OLD_LENGTH,
                    "length": OLD_LENGTH, "status": 255} or
            checkpoint != {"header": CHECKPOINT_HEADER,
                           "data": CHECKPOINT_HEADER - 124,
                           "length": 124, "status": 255}):
        raise RuntimeError("source is not the pinned checkpoint fixture")
    old_bytes = image[16 + old["data"]:16 + OLD_HEADER + 44]
    checkpoint_bytes = image[16 + checkpoint["data"]:16 + CHECKPOINT_HEADER + 44]
    if (fnv1a(old_bytes) != OLD_RECORD_FNV or
            fnv1a(checkpoint_bytes) != CHECKPOINT_RECORD_FNV):
        raise RuntimeError("old hook or checkpoint record changed")
    start = FREE_HEADER - NEW_LENGTH
    if (start < 0x680000 or
            image[16 + start:16 + FREE_HEADER + 44] !=
            b"\xff" * (NEW_LENGTH + 44)):
        raise RuntimeError("new record target is not erased")

    data, header, record_info = build_record(
        output / "record", runner=True, restore_15=True,
        checkpoint_manifest=FIXTURE_MANIFEST)
    data, header = bytearray(data), bytearray(header)
    data[20:28] = b"GCFIXC\0\0"
    struct.pack_into("<8H", header, 28,
                     *(0xE800 + ord(ch) - ord("A") for ch in "GCFIXC"), 0, 0)
    data, header = bytes(data), bytes(header)
    if len(data) != NEW_LENGTH or len(header) != 44:
        raise RuntimeError("GCFIXC layout changed")

    key_headers = tuple((present[name]["header"],
                         fnv1a(image[16 + present[name]["header"]:
                                     16 + present[name]["header"] + 44]))
                        for name in ("APPIMG", "EVCAPP", "ICOAPP"))
    old_spans = ((old["data"], len(old_bytes), OLD_RECORD_FNV),
                 (checkpoint["data"], len(checkpoint_bytes),
                  CHECKPOINT_RECORD_FNV))
    stages = []
    for offset in range(0, NEW_LENGTH, BLOCK):
        preflight = ((start, NEW_LENGTH + 44,
                      fnv1a(b"\xff" * (NEW_LENGTH + 44))) if offset == 0 else
                     (start, offset, fnv1a(data[:offset])))
        stages.append(make_stage(
            output, offset // BLOCK, "data", start + offset,
            data[offset:offset + BLOCK], preflight=preflight,
            required_headers=key_headers, required_spans=old_spans))

    layout = Layout(free_header=FREE_HEADER, old_header=OLD_HEADER,
                    old_record_fnv=OLD_RECORD_FNV,
                    required_headers=key_headers,
                    old_name="GCFIXB", new_name="GCFIXC")
    retire = output / "retire.S"
    retire_program = output / "retire.py"
    retire.write_text(retire_source(
        start, fnv1a(data), layout, new_data_size=NEW_LENGTH,
        extra_required_spans=(old_spans[1],)), encoding="utf-8")
    run(output / "retire-build.txt", "python", str(ROOT / "tools/build.py"),
        str(retire), "--output", str(retire_program))
    stages.append({"index": len(stages), "label": "retire-GCFIXB",
                   "program": str(retire_program),
                   "program_sha256": hashlib.sha256(retire_program.read_bytes()).hexdigest(),
                   "target_vma": f"0x{OLD_HEADER + 4:08x}", "bytes": 1})

    retired_old = bytearray(old_bytes)
    retired_old[OLD_LENGTH + 4] = 0
    retired_spans = ((old["data"], len(old_bytes), fnv1a(retired_old)),
                     old_spans[1])
    stages.append(make_stage(
        output, len(stages), "header-tail", FREE_HEADER + 4, header[4:],
        preflight=(start, NEW_LENGTH, fnv1a(data)),
        required_headers=key_headers, required_spans=retired_spans))
    stages.append(make_stage(
        output, len(stages), "header-magic", FREE_HEADER, header[:4],
        preflight=(start, NEW_LENGTH + 44,
                   fnv1a(data + b"\xff" * 4 + header[4:])),
        required_headers=key_headers, required_spans=retired_spans))
    manifest = {
        "source_flash": str(source_flash.resolve()),
        "source_flash_sha256": hashlib.sha256(image).hexdigest(),
        "old_header": OLD_HEADER, "checkpoint_header": CHECKPOINT_HEADER,
        "new_data_vma": start, "new_header_vma": FREE_HEADER,
        "new_data_sha256": hashlib.sha256(data).hexdigest(),
        "new_record_fnv1a32": f"0x{fnv1a(data + header):08x}",
        "selector_bytes": record_info["selector_bytes"],
        "stages": stages,
        "scope": "exact-layout disposable emulator package; do not transfer to hardware",
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n",
                                          encoding="utf-8")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_flash", type=Path)
    parser.add_argument("--output-dir", type=Path,
                        default=ROOT / ".build/gc-checkpoint-upgrade")
    args = parser.parse_args()
    print(json.dumps(build(args.source_flash, args.output_dir), indent=2))
