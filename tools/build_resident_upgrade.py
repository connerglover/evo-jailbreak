"""Build guarded emulator stages to install a 12 KiB resident GCFIXB.

The source is the post-GC 4 KiB GCFIXB physical-order emulator fixture. The
output is disposable emulator material, not a calculator installation package.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build_gc_fix14 import Layout, retire_source
from build_grouped_stage_bundle import build as build_bundle
from build_segmented_app_installer import fnv1a, make_stage
from validate_archive_wrap import run
from validate_guest_grouped_bundle import build_runner


SOURCE = ROOT / ".build/gc-home-fix15-small-test-d5z6a91f/working.flash"
DONOR = ROOT / ".build/two-stage-gc-restart-ezbusdwh/compacted.flash"
BLOCK = 256
OLD_LENGTH = 4096
NEW_LENGTH = 12288


def build(source_flash: Path, donor_flash: Path, output: Path,
          *, legacy_runner: bool = False) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    source = source_flash.read_bytes()
    donor = donor_flash.read_bytes()
    source_entries = entries(source)
    old = [e for e in source_entries
           if e.name == "GCFIXB" and e.status == 255 and e.length == OLD_LENGTH]
    donor_hooks = [e for e in entries(donor)
                   if e.name == "GCFIXB" and e.status == 255 and
                   e.length == NEW_LENGTH]
    if len(old) != 1 or len(donor_hooks) != 1:
        raise RuntimeError("expected one 4 KiB source and one 12 KiB donor GCFIXB")
    old = old[0]
    donor_hook = donor_hooks[0]
    free = source_entries[-1].data - 44
    start = free - NEW_LENGTH
    if old.data - 44 != free or start < 0x680000 or \
            source[16 + start:16 + free + 44] != b"\xff" * (NEW_LENGTH + 44):
        raise RuntimeError("source Archive lacks the expected erased adjacent span")
    old_bytes = source[16 + old.data:16 + old.header + 44]
    old_fnv = fnv1a(old_bytes)
    retired_old = bytearray(old_bytes)
    retired_old[OLD_LENGTH + 4] = 0
    retired_fnv = fnv1a(retired_old)
    bundle = build_bundle(donor, output / "bundle",
                          retired_4k_fnv=retired_fnv,
                          legacy_runner=legacy_runner)
    grouped_data = (output / "bundle/GCFIXC.data.bin").read_bytes()
    grouped_header = (output / "bundle/GCFIXC.header.bin").read_bytes()
    runner = build_runner(output, bundle, grouped_data, grouped_header,
                          retired_4k_fnv=retired_fnv)
    donor_record = bytearray(donor[16 + donor_hook.data:
                                   16 + donor_hook.header + 44])
    if len(donor_record) != NEW_LENGTH + 44:
        raise RuntimeError("donor GCFIXB is truncated")
    donor_record[8192:NEW_LENGTH] = b"\xff" * (NEW_LENGTH - 8192)
    donor_record[8192:8192 + len(runner)] = runner
    data = bytes(donor_record[:NEW_LENGTH])
    header = bytes(donor_record[NEW_LENGTH:])
    if header[:4] != b"2TE#" or header[4] != 255:
        raise RuntimeError("donor GCFIXB header is not active")
    key_headers = tuple((e.header, fnv1a(source[16 + e.header:
                                              16 + e.header + 44]))
                        for e in source_entries
                        if e.name in ("APPIMG", "EVCAPP", "ICOAPP") and
                        e.status == 255)
    if len(key_headers) != 3:
        raise RuntimeError("missing active App or icon records")
    old_span = (old.data, len(old_bytes), old_fnv)
    stages = []
    for offset in range(0, NEW_LENGTH, BLOCK):
        block = data[offset:offset + BLOCK]
        if block == b"\xff" * BLOCK:
            continue
        preflight = ((start, NEW_LENGTH + 44,
                      fnv1a(b"\xff" * (NEW_LENGTH + 44))) if offset == 0 else
                     (start, offset, fnv1a(data[:offset])))
        stages.append(make_stage(
            output, offset // BLOCK, "data", start + offset,
            block, preflight=preflight,
            required_headers=key_headers, required_spans=(old_span,)))

    layout = Layout(free_header=free, old_header=old.header,
                    old_record_fnv=old_fnv, required_headers=key_headers,
                    old_name="GCFIXB", new_name="GCFIXB")
    retire = output / "retire.S"
    retire_program = output / "retire.py"
    retire.write_text(retire_source(start, fnv1a(data), layout,
                                    new_data_size=NEW_LENGTH), encoding="utf-8")
    run(output / "retire-build.txt", "python", str(ROOT / "tools/build.py"),
        str(retire), "--output", str(retire_program))
    stages.append({"index": NEW_LENGTH // BLOCK, "label": "retire-old-GCFIXB",
                   "program": str(retire_program),
                   "program_sha256": hashlib.sha256(retire_program.read_bytes()).hexdigest(),
                   "target_vma": f"0x{old.header + 4:08x}", "bytes": 1})
    retired_span = (old.data, len(old_bytes), fnv1a(retired_old))
    stages.append(make_stage(
        output, NEW_LENGTH // BLOCK + 1, "header-tail", free + 4, header[4:],
        preflight=(start, NEW_LENGTH, fnv1a(data)),
        required_headers=key_headers, required_spans=(retired_span,)))
    stages.append(make_stage(
        output, NEW_LENGTH // BLOCK + 2, "header-magic", free, header[:4],
        preflight=(start, NEW_LENGTH + 44,
                   fnv1a(data + b"\xff" * 4 + header[4:])),
        required_headers=key_headers, required_spans=(retired_span,)))
    manifest = {"source_flash_sha256": hashlib.sha256(source).hexdigest(),
                "donor_flash_sha256": hashlib.sha256(donor).hexdigest(),
                "source_record_fnv": f"0x{old_fnv:08x}",
                "target_data_vma": start, "target_header_vma": free,
                "target_data_sha256": hashlib.sha256(data).hexdigest(),
                "target_header_sha256": hashlib.sha256(header).hexdigest(),
                "resident_runner_bytes": len(runner), "stages": stages,
                "scope": "exact-layout disposable emulator package; no hardware use"}
    (output / "GCFIXB.data.bin").write_bytes(data)
    (output / "GCFIXB.header.bin").write_bytes(header)
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n",
                                          encoding="utf-8")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--donor", type=Path, default=DONOR)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--legacy-runner", action="store_true",
                        help="use the pinned 648-byte runner for the measured v5 base")
    args = parser.parse_args()
    result = build(args.source, args.donor, args.output_dir,
                   legacy_runner=args.legacy_runner)
    print(json.dumps({key: value for key, value in result.items()
                      if key != "stages"} | {"stage_count": len(result["stages"])},
                     indent=2))
