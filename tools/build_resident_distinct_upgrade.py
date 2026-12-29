"""Build a guarded, emulator-only GCFIXB to GCFIXD migration.

The new record becomes active before the old hook is retired. Its stack stub
selects GCFIXD by exact name, so both records can coexist across a reset.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build import compile_payload
from build_gc_fix14 import Layout, retire_source
from build_grouped_stage_bundle import build as build_bundle
from build_segmented_app_installer import fnv1a, make_stage
from validate_archive_wrap import run
from validate_guest_grouped_bundle import build_runner
from probe_evop_relocated_runner import relocate_data


BLOCK = 256


def build(source_path: Path, base_dir: Path, output: Path,
          *, relocate_evop: bool = False) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    source = source_path.read_bytes()
    base = json.loads((base_dir / "manifest.json").read_text(encoding="utf-8"))
    if hashlib.sha256(source).hexdigest() != base["source_flash_sha256"]:
        raise RuntimeError("source differs from the guarded base package")
    old = [e for e in entries(source) if e.name == "GCFIXB" and e.status == 255
           and e.length == 4096]
    if len(old) != 1:
        raise RuntimeError("expected one active 4 KiB GCFIXB")
    old = old[0]
    start, free = base["target_data_vma"], base["target_header_vma"]
    if (old.data - 44 != free or
            source[16 + start:16 + free + 44] != b"\xff" * (12288 + 44)):
        raise RuntimeError("target is not the adjacent erased span")
    data = bytearray((base_dir / "GCFIXB.data.bin").read_bytes())
    evop_relocation = (relocate_data(data, output / "evop-runner")
                       if relocate_evop else None)
    header = bytearray((base_dir / "GCFIXB.header.bin").read_bytes())
    stub, _ = compile_payload(ROOT / "payload/archive_gc_stack_relocator.S",
                              output / "strict-stub", ("EVO_GC_STUB_GCFIXD=1",))
    if len(stub) > 72:
        raise RuntimeError("GCFIXD stack stub does not fit")
    data[20:28] = b"GCFIXD\0\0"
    data[32:104] = stub + b"\xff" * (72 - len(stub))
    struct.pack_into("<8H", header, 28,
                     *(0xE800 + ord(ch) - ord("A") for ch in "GCFIXD"), 0, 0)
    data, header = bytes(data), bytes(header)
    synthetic = bytearray(source)
    synthetic[16 + start:16 + free + 44] = data + header
    grouped = build_bundle(bytes(synthetic), output / "bundle", old_name="GCFIXD")
    grouped_data = (output / "bundle/GCFIXC.data.bin").read_bytes()
    grouped_header = (output / "bundle/GCFIXC.header.bin").read_bytes()
    runner = build_runner(output, grouped, grouped_data, grouped_header,
                          old_name="GCFIXD")
    data = bytearray(data)
    data[8192:12288] = b"\xff" * 4096
    data[8192:8192 + len(runner)] = runner
    data = bytes(data)
    old_record = source[16 + old.data:16 + old.header + 44]
    old_span = (old.data, len(old_record), fnv1a(old_record))
    keys = tuple((e.header, fnv1a(source[16 + e.header:16 + e.header + 44]))
                 for e in entries(source)
                 if e.name in ("APPIMG", "EVCAPP", "ICOAPP") and e.status == 255)
    if len(keys) != 3:
        raise RuntimeError("missing App or icon record")
    stages = []
    for offset in range(0, 12288, 256):
        block = data[offset:offset + 256]
        if block == b"\xff" * 256:
            continue
        # Keep the later span erased, but let make_stage's exact-word prefix
        # check resume block zero after an interrupted first flash write.
        preflight = ((start + BLOCK, 12332 - BLOCK,
                      fnv1a(b"\xff" * (12332 - BLOCK))) if offset == 0
                     else (start, offset, fnv1a(data[:offset])))
        stages.append(make_stage(output, offset // 256, "data", start + offset,
                                 block, preflight=preflight,
                                 required_headers=keys, required_spans=(old_span,)))
    stages.append(make_stage(output, 48, "header-tail", free + 4, header[4:],
                             preflight=(start, 12288, fnv1a(data)),
                             required_headers=keys, required_spans=(old_span,)))
    stages.append(make_stage(output, 49, "header-magic", free, header[:4],
                             preflight=(start, 12332,
                                        fnv1a(data + b"\xff" * 4 + header[4:])),
                             required_headers=keys, required_spans=(old_span,)))
    layout = Layout(free_header=free, old_header=old.header,
                    old_record_fnv=fnv1a(old_record), required_headers=keys,
                    old_name="GCFIXB", new_name="GCFIXD")
    retire = retire_source(start, fnv1a(data), layout, new_data_size=12288,
                           extra_required_spans=((start, 12332,
                                                  fnv1a(data + header)),))
    erased = f"0x{fnv1a(b'\xff' * 44):08x}"
    if retire.count(erased) != 1:
        raise RuntimeError("retire header guard changed")
    retire = retire.replace(erased, f"0x{fnv1a(header):08x}")
    retire_source_path = output / "stage-50-retire.S"
    retire_program = output / "stage-50-retire.py"
    retire_source_path.write_text(retire, encoding="utf-8")
    run(output / "stage-50-retire-build.txt", "python",
        str(ROOT / "tools/build.py"), str(retire_source_path),
        "--output", str(retire_program))
    stages.append({"index": 50, "label": "retire-old-GCFIXB",
                   "target_vma": f"0x{old.header + 4:08x}", "bytes": 1,
                   "program": str(retire_program),
                   "program_sha256": hashlib.sha256(retire_program.read_bytes()).hexdigest()})
    (output / "GCFIXD.data.bin").write_bytes(data)
    (output / "GCFIXD.header.bin").write_bytes(header)
    manifest = {"source_flash_sha256": hashlib.sha256(source).hexdigest(),
                "source_record_fnv": f"0x{fnv1a(old_record):08x}",
                "target_name": "GCFIXD", "target_data_vma": start,
                "target_header_vma": free,
                "target_data_sha256": hashlib.sha256(data).hexdigest(),
                "target_header_sha256": hashlib.sha256(header).hexdigest(),
                "commit_order": "activate new; retire old",
                "resident_runner_bytes": len(runner),
                "evop_relocation": evop_relocation,
                "stages": stages, "scope": "disposable emulator only"}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n",
                                          encoding="utf-8")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--base-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--relocate-evop", action="store_true")
    args = parser.parse_args()
    result = build(args.source, args.base_dir, args.output_dir,
                   relocate_evop=args.relocate_evop)
    print(json.dumps({"output": str(args.output_dir),
                      "stage_count": len(result["stages"]),
                      "target": result["target_name"]}, indent=2))
