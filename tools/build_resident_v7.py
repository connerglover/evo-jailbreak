"""Build a v7 resident installer with eager icons and a full-module gate.

This source-generated candidate uses pinned disposable v6 emulator fixtures.
It never accesses a serial port or a physical calculator.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build_gc_fix14 import Layout, retire_source
from build_segmented_app_installer import fnv1a, make_stage
from probe_resident_full_module_gate import ORDER, record
import probe_resident_full_module_gate as gate
from rebuild_resident_v6 import (
    SOURCE_SHA256, repairable_data_stages, repairable_magic_stage,
    repairable_retirement, verify as verify_v6,
)
from validate_archive_wrap import run


V6_D_SHA256 = "a99b5bfb0c9bc8fe219666deac7c0805aceb5dbc34892ca184aa28a6ccb52f98"
V6_C_SHA256 = "9434c5f838a3b3b6fbaa35809eb47444c95b20cb6bdb1bb796587f943aadc751"
V6_PACKAGE_SHA256 = "9bea69ac09b13f122c40c5ec45188eba7cbbd0f693e108bfa923d30f085faafe"
BLOCK = 256


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def build(v6_build: Path, source_flash: Path, installed_d: Path,
          installed_c: Path, v6_wrapper_package: Path, output: Path,
          v6_package: Path | None = None) -> dict:
    if output.exists():
        raise RuntimeError(f"v7 build output already exists: {output}")
    verify_v6(v6_build)
    source, d_flash, c_flash = (path.read_bytes() for path in
                                (source_flash, installed_d, installed_c))
    if (digest(source) != SOURCE_SHA256 or digest(d_flash) != V6_D_SHA256 or
            digest(c_flash) != V6_C_SHA256):
        raise RuntimeError("v7 source or completed v6 guest fixture changed")
    v6_stage = v6_build / "candidate"
    v6_bundle = v6_stage / "bundle"
    v6_manifest = json.loads((v6_stage / "manifest.json").read_text(encoding="utf-8"))
    wrappers = json.loads((v6_wrapper_package / "manifest.json").read_text(
        encoding="utf-8"))
    if (v6_manifest["target_name"] != "GCFIXD" or
            wrappers["source_hook_data_sha256"] != v6_manifest["target_data_sha256"] or
            wrappers["transfer_order"] != ["EVSA", "EVSB", "EVSC", "EVSD", "EVCKPA"]):
        raise RuntimeError("v6 stage and wrapper provenance differs")
    if v6_package is None:
        v6_package = ROOT / ".build/evo-sdk-release-v6-candidate.zip"
    if digest(v6_package.read_bytes()) != \
            V6_PACKAGE_SHA256:
        raise RuntimeError("immutable v6 package ZIP differs")
    output.mkdir(parents=True)
    (output / "gate").mkdir()
    previous_bundle = gate.BUNDLE
    try:
        gate.BUNDLE = v6_bundle
        patched, guarded_wrapper, info = gate.build_guarded(
            output / "gate", d_flash, wrappers, c_flash)
    finally:
        gate.BUNDLE = previous_bundle
    hook = record(patched, "GCFIXD")
    data = patched[16 + hook.data:16 + hook.header]
    header = patched[16 + hook.header:16 + hook.header + 44]
    v6_data = (v6_stage / "GCFIXD.data.bin").read_bytes()
    if (len(data) != 12288 or header != (v6_stage / "GCFIXD.header.bin").read_bytes() or
            data[:8192] != v6_data[:8192] or data[8192 + info["runner_bytes"]:] !=
            v6_data[8192 + info["runner_bytes"]:] or
            d_flash[16 + 0x380000:16 + 0x680000] !=
            patched[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("v7 hook changed bytes outside the resident runner")
    old = [entry for entry in entries(source)
           if entry.name == "GCFIXB" and entry.status == 255 and entry.length == 4096]
    if len(old) != 1:
        raise RuntimeError("source lacks exactly one old active GCFIXB")
    old = old[0]
    start, free = v6_manifest["target_data_vma"], v6_manifest["target_header_vma"]
    if (old.data - 44 != free or
            source[16 + start:16 + free + 44] != bytes([255]) * 12332):
        raise RuntimeError("source target is not the adjacent erased span")
    old_record = source[16 + old.data:16 + old.header + 44]
    old_span = (old.data, len(old_record), fnv1a(old_record))
    keys = tuple((entry.header, fnv1a(source[16 + entry.header:16 + entry.header + 44]))
                 for entry in entries(source)
                 if entry.name in ("APPIMG", "EVCAPP", "ICOAPP") and entry.status == 255)
    if len(keys) != 3:
        raise RuntimeError("source lacks three guarded App headers")
    stage_dir = output / "candidate"
    stage_dir.mkdir()
    (stage_dir / "GCFIXD.data.bin").write_bytes(data)
    (stage_dir / "GCFIXD.header.bin").write_bytes(header)
    stages = []
    for offset in range(0, 12288, BLOCK):
        part = data[offset:offset + BLOCK]
        if part == bytes([255]) * BLOCK:
            continue
        preflight = ((start + BLOCK, 12332 - BLOCK,
                      fnv1a(bytes([255]) * (12332 - BLOCK))) if offset == 0
                     else (start, offset, fnv1a(data[:offset])))
        stages.append(make_stage(stage_dir, offset // BLOCK, "data", start + offset,
                                 part, preflight=preflight,
                                 required_headers=keys, required_spans=(old_span,)))
    stages.append(make_stage(stage_dir, 48, "header-tail", free + 4, header[4:],
                             preflight=(start, 12288, fnv1a(data)),
                             required_headers=keys, required_spans=(old_span,)))
    stages.append(make_stage(stage_dir, 49, "header-magic", free, header[:4],
                             preflight=(start, 12332,
                                        fnv1a(data + bytes([255]) * 4 + header[4:])),
                             required_headers=keys, required_spans=(old_span,)))
    layout = Layout(free_header=free, old_header=old.header,
                    old_record_fnv=fnv1a(old_record), required_headers=keys,
                    old_name="GCFIXB", new_name="GCFIXD")
    retire = retire_source(start, fnv1a(data), layout, new_data_size=12288,
                           extra_required_spans=((start, 12332,
                                                  fnv1a(data + header)),))
    erased = f"0x{fnv1a(bytes([255]) * 44):08x}"
    if retire.count(erased) != 1:
        raise RuntimeError("retirement header guard changed")
    retire = retire.replace(erased, f"0x{fnv1a(header):08x}")
    retire_source_path = stage_dir / "stage-50-retire.S"
    retire_program = stage_dir / "stage-50-retire.py"
    retire_source_path.write_text(retire, encoding="utf-8")
    run(stage_dir / "stage-50-retire-build.txt", "python",
        str(ROOT / "tools/build.py"), str(retire_source_path),
        "--output", str(retire_program))
    stages.append({"index": 50, "label": "retire-old-GCFIXB",
                   "target_vma": f"0x{old.header + 4:08x}", "bytes": 1,
                   "program": str(retire_program),
                   "program_sha256": digest(retire_program.read_bytes())})
    candidate = {"source_flash_sha256": digest(source),
                 "source_record_fnv": f"0x{fnv1a(old_record):08x}",
                 "target_name": "GCFIXD", "target_data_vma": start,
                 "target_header_vma": free,
                 "target_data_sha256": digest(data),
                 "target_header_sha256": digest(header),
                 "commit_order": "activate new; retire old",
                 "resident_runner_bytes": info["runner_bytes"],
                 "evop_relocation": v6_manifest["evop_relocation"],
                 "stages": stages,
                 "scope": "disposable emulator only; hardware disabled"}
    repairable_data_stages(stage_dir, candidate)
    repairable_retirement(stage_dir, candidate)
    repairable_magic_stage(stage_dir, candidate)
    if len(stages) != 41:
        raise RuntimeError("v7 guarded stage sequence changed")
    bundle_dir = stage_dir / "bundle"
    bundle_dir.mkdir()
    for name in ("GCFIXC.data.bin", "GCFIXC.header.bin"):
        shutil.copyfile(v6_bundle / name, bundle_dir / name)
    shutil.copyfile(output / "gate/EVSA-gated.c", bundle_dir / "EVSA-gated.c")
    upgraded = json.loads((output / "gate/bundle-manifest.json").read_text(
        encoding="utf-8"))
    for item in upgraded["modules"]:
        original = Path(item["file"])
        destination = bundle_dir / f"{item['name']}.py"
        shutil.copyfile(original, destination)
        item["file"] = str(destination)
        if digest(destination.read_bytes()) != item["program_sha256"]:
            raise RuntimeError(f"{item['name']} source differs")
    upgraded["output"] = str(bundle_dir)
    write_json(bundle_dir / "manifest.json", upgraded)
    wrapper_dir = output / "wrappers"
    wrapper_dir.mkdir()
    listed = {item["name"]: item for item in wrappers["records"]}
    wrapper_records = []
    for name in ORDER:
        prior = guarded_wrapper if name == "EVSA" else Path(listed[name]["wrapper"])
        destination = wrapper_dir / f"{name}.8py2"
        shutil.copyfile(prior, destination)
        if name != "EVSA" and digest(destination.read_bytes()) != listed[name]["wrapper_sha256"]:
            raise RuntimeError(f"{name} wrapper differs from v6")
        wrapper_records.append({"name": name, "wrapper": str(destination),
                                "wrapper_sha256": digest(destination.read_bytes())})
    write_json(wrapper_dir / "manifest.json", {
        "transfer_order": list(ORDER), "records": wrapper_records,
        "source_hook_data_sha256": digest(data),
        "source_hook_header_sha256": digest(header),
        "new_data_sha256": digest((bundle_dir / "GCFIXC.data.bin").read_bytes()),
        "new_header_sha256": digest((bundle_dir / "GCFIXC.header.bin").read_bytes()),
        "scope": "offline emulator package only; no hardware mode",
    })
    artifacts = {}
    for path in sorted(stage_dir.rglob("*")) + sorted(wrapper_dir.rglob("*")):
        if path.is_file() and path.suffix in (".bin", ".py", ".8py2", ".c"):
            artifacts[path.relative_to(output).as_posix()] = digest(path.read_bytes())
    result = {"format": "evo-resident-v7-source-build",
              "source_flash_sha256": digest(source),
              "v6_d_flash_sha256": digest(d_flash),
              "v6_c_flash_sha256": digest(c_flash),
              "v6_build_index_sha256": digest((v6_build / "v6-index.json").read_bytes()),
              "v6_package_sha256": V6_PACKAGE_SHA256,
              "target_data_sha256": digest(data),
              "target_header_sha256": digest(header),
              "grouped_data_sha256": digest((bundle_dir / "GCFIXC.data.bin").read_bytes()),
              "gated_evsa_payload_bytes": info["gated_payload_bytes"],
              "stage_count": len(stages), "transfer_order": list(ORDER),
              "artifacts": artifacts,
              "scope": "source-generated disposable emulator package; hardware disabled"}
    write_json(output / "v7-index.json", result)
    return result


def verify(output: Path) -> dict:
    index = json.loads((output / "v7-index.json").read_text(encoding="utf-8"))
    if (index.get("format") != "evo-resident-v7-source-build" or
            index.get("source_flash_sha256") != SOURCE_SHA256 or
            index.get("v6_d_flash_sha256") != V6_D_SHA256 or
            index.get("v6_c_flash_sha256") != V6_C_SHA256 or
            index.get("v6_package_sha256") != V6_PACKAGE_SHA256 or
            index.get("stage_count") != 41 or
            index.get("transfer_order") != list(ORDER)):
        raise RuntimeError("v7 source build index differs")
    files = index["artifacts"]
    for name, expected in files.items():
        path = Path(name)
        if (path.is_absolute() or ".." in path.parts or
                digest((output / path).read_bytes()) != expected):
            raise RuntimeError(f"v7 artifact differs: {name}")
    candidate = json.loads((output / "candidate/manifest.json").read_text(
        encoding="utf-8"))
    if (candidate["target_data_sha256"] != index["target_data_sha256"] or
            candidate["target_header_sha256"] != index["target_header_sha256"] or
            len(candidate["stages"]) != 41):
        raise RuntimeError("v7 guarded stages differ from index")
    return {"stage_count": 41, "artifact_count": len(files),
            "target_data_sha256": index["target_data_sha256"],
            "scope": index["scope"]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--v6-build", type=Path)
    parser.add_argument("--source-flash", type=Path)
    parser.add_argument("--installed-d", type=Path)
    parser.add_argument("--installed-c", type=Path)
    parser.add_argument("--v6-wrappers", type=Path)
    parser.add_argument("--v6-package", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    if args.verify:
        if any((args.v6_build, args.source_flash, args.installed_d,
                args.installed_c, args.v6_wrappers, args.v6_package,
                args.output_dir)):
            parser.error("--verify takes no build inputs")
        result = verify(args.verify.resolve())
    else:
        if not all((args.v6_build, args.source_flash, args.installed_d,
                    args.installed_c, args.v6_wrappers, args.output_dir)):
            parser.error("build needs all six input paths")
        result = build(args.v6_build.resolve(), args.source_flash.resolve(),
                       args.installed_d.resolve(), args.installed_c.resolve(),
                       args.v6_wrappers.resolve(), args.output_dir.resolve(),
                       args.v6_package.resolve() if args.v6_package else None)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
