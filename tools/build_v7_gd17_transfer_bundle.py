"""Build a portable, guest-only GD17 -> D -> E migration bundle.

The ZIP contains writers and source, never the 13 archived user variables.
Physical dispatch is deliberately absent.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import zipfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from usb_client import load_client
from build_v7_gd17_dual_migration import (SOURCE, SOURCE_SHA, PHYSICAL_GD17_SHA,
                                          build as build_d, checked_inputs, digest)
from build_v7_gd17_physical_rebased_guest import build as build_corrected_guest
from validate_v7_physical_dual_rebound import build as build_e
from validate_v7_physical_dual_guest import build_stages as build_e_stages


BACKUPS = ROOT / ".build/usb-control/v7-data-after-gd12-2026-12-30-a/GD17/evidence"
E_DATA_SHA = "ccc0bdff393b6e57fdc3ab71234d0f7bb42a7f55d853de23c1cf6dcc6de8d4f6"
CORRECTED_GUEST_SHA = "291f101411f4df269d171b8401234c99e3ad193471beaadb8b509e3d4010bcf5"
FORMAT = "v7-gd17-dual-transfer-guest-v1"
PHYSICAL_DISPATCH_ENABLED = False
USER_NAMES = ("APPIMG", "EVCAPP", "ICOAPP", "EzDcSave", "TI_DRAW", "TI_IMAGE",
              *(f"Image{index}" for index in range(1, 8)))


def backup_index(source: bytes) -> dict:
    users = [e for e in entries(source)
             if e.status == 255 and e.name != "GCFIXB"]
    if len(users) != 13:
        raise RuntimeError("source lacks 13 active archived user records")
    client = load_client()
    remaining = {item.header: item for item in users}
    result = {}
    for name in USER_NAMES:
        files = sorted(BACKUPS.glob(f"baseline-{name}-*.bin"))
        if len(files) != 3:
            raise RuntimeError(f"missing triple GD17 backup for {name}")
        hashes = {digest(path.read_bytes()) for path in files}
        sizes = {path.stat().st_size for path in files}
        if len(hashes) != 1 or len(sizes) != 1:
            raise RuntimeError(f"GD17 backup copies differ for {name}")
        exported = files[0].read_bytes()
        # Physical USB saved the guest CBOR object plus a two-byte framing
        # suffix. Match decoded variable bytes to exactly one raw record.
        obj = client.cbor_loads(exported[:-2], reject_duplicate_keys=True)
        payload = obj.get("data")
        found = [item for item in remaining.values()
                 if source[16 + item.data + 8:16 + item.data + item.length] == payload]
        if len(found) != 1:
            raise RuntimeError(f"GD17 export {name} does not identify one Archive record")
        item = found[0]
        remaining.pop(item.header)
        result[name] = {
            "physical_export_sha256": hashes.pop(),
            "physical_export_bytes": sizes.pop(), "required_copies": 3,
            "archive_record_sha256": digest(source[16 + item.data:
                                                     16 + item.header + 44]),
            "archive_header_vma": f"0x{item.header:08x}",
            "archive_length": item.length}
    if remaining:
        raise RuntimeError("physical backup exports did not cover every user record")
    return dict(sorted(result.items()))


def _copy(files: dict[str, str], base: Path, source: Path, destination: str) -> None:
    target = base / destination
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    files[destination] = digest(target.read_bytes())


def _stage_group(files: dict[str, str], package: Path, build: Path,
                 manifest: dict, group: str, data_name: str) -> list[dict]:
    result = []
    for stage in manifest["stages"]:
        program = Path(stage["program"])
        index = stage["index"]
        stem = f"stage-{index:02d}-{stage['label']}"
        path = f"{group}/stages/{stem}.py"
        source = f"{group}/sources/{stem}.S"
        if digest(program.read_bytes()) != stage["program_sha256"]:
            raise RuntimeError(f"{group} stage {index} changed before packaging")
        _copy(files, package, program, path)
        _copy(files, package, program.with_suffix(".S"), source)
        result.append({"id": f"{group}:{index:02d}", "group": group,
                       "index": index, "label": stage["label"],
                       "program": path, "program_sha256": files[path],
                       "source": source, "source_sha256": files[source],
                       "target_vma": stage["target_vma"], "bytes": stage["bytes"],
                       "content_sha256": stage.get("content_sha256")})
    for suffix in ("data", "header"):
        original = build / f"{data_name}.{suffix}.bin"
        _copy(files, package, original, f"{group}/{data_name}.{suffix}.bin")
    return result


def build(output_zip: Path) -> dict:
    if output_zip.exists():
        raise RuntimeError("choose a new ZIP output; existing package is immutable")
    original, _, _, _ = checked_inputs()
    work = Path(tempfile.mkdtemp(prefix="v7-gd17-transfer-build-", dir=ROOT / ".build"))
    correction = build_corrected_guest(work / "corrected-guest", verify_usb=False)
    source = (work / "corrected-guest/physical-payload-guest.flash").read_bytes()
    if (correction["corrected_guest_sha256"] != CORRECTED_GUEST_SHA or
            digest(source) != CORRECTED_GUEST_SHA or
            correction["physical_payload_mismatches_after"]):
        raise RuntimeError("physical-payload guest correction differs")
    backups = backup_index(source)
    d_build = work / "source-d"
    d_info = build_d(d_build)
    e_build = work / "source-e"
    _, _, e_info = build_e(e_build)
    if e_info["GCFIXE_sha256"] != E_DATA_SHA:
        raise RuntimeError("rebound E source differs from pinned checked build")
    e_stages = build_e_stages(e_build, (e_build / "old-completed.flash").read_bytes(),
                              "guest-stages")
    files: dict[str, str] = {}
    package = work / "package"
    package.mkdir()
    d_manifest = json.loads((d_build / "manifest.json").read_text())
    d_items = _stage_group(files, package, d_build, d_manifest, "d", "GCFIXD")
    e_items = _stage_group(files, package, e_build / "candidate", e_stages,
                           "e", "GCFIXE")
    _copy(files, package, e_build / "GD00.8py2", "e/GD00.8py2")
    _copy(files, package, e_build / "native-grouped-runner/payload.bin",
          "followup/native-grouped-runner/payload.bin")
    for item in ("GCFIXC.data.bin", "GCFIXC.header.bin"):
        _copy(files, package, e_build / "grouped" / item,
              f"followup/bundle/{item}")
    grouped = json.loads((e_build / "grouped/manifest.json").read_text())
    modules = []
    for item in grouped["modules"]:
        name = item["name"]
        path = f"followup/bundle/{name}.py"
        source_file = (e_build / "grouped" /
                       ("EVSA-gated.c" if name == "EVSA" else f"{name}.c"))
        source_path = f"followup/sources/{name}.c"
        _copy(files, package, Path(item["file"]), path)
        _copy(files, package, source_file, source_path)
        modules.append({"name": name, "program": path,
                        "program_sha256": files[path],
                        "source": source_path,
                        "source_sha256": files[source_path],
                        "record_length": item["record_length"],
                        "payload_bytes": item["payload_bytes"],
                        "payload_fnv": item["payload_fnv"]})
    user_records = {name: {k: v for k, v in item.items()
                           if k.startswith("archive_")}
                    for name, item in backups.items()}
    index = {"format": FORMAT, "physical_dispatch_enabled": False,
             "input": {"guest_GD17_flash_sha256": CORRECTED_GUEST_SHA,
                       "derived_from_stale_GD17_guest_sha256": SOURCE_SHA,
                       "physical_export_payloads_equal_guest": True,
                       "physical_raw_archive_headers_available": False,
                       "reviewed_physical_GD17_boundary_sha256": PHYSICAL_GD17_SHA,
                       "signed_region_sha256": digest(source[16 + 0x380000:
                                                               16 + 0x680000]),
                       "user_archive_records": user_records,
                       "physical_backup_exports": {
                           name: {"sha256": item["physical_export_sha256"],
                                  "bytes": item["physical_export_bytes"],
                                  "required_copies": 3}
                           for name, item in backups.items()}},
             "groups": [{"name": "complete-original-d", "stage_ids":
                         [item["id"] for item in d_items],
                         "guard": "GD00-GD17 exact prefix, erased suffix, old B and 3 App headers"},
                        {"name": "append-rebound-e", "stage_ids":
                         [item["id"] for item in e_items],
                         "guard": "completed D raw record, erased 12 KiB E span, 3 App headers"},
                        {"name": "activate-gcfixc", "module_names":
                         [item["name"] for item in modules],
                         "guard": "all four grouped modules and checkpoint before GCFIXC write"}],
             "stages": d_items + e_items,
             "followup": {"modules": modules, "old_name": "GCFIXE",
                          "data_sha256": files["followup/bundle/GCFIXC.data.bin"],
                          "header_sha256": files["followup/bundle/GCFIXC.header.bin"],
                          "runner_sha256": files[
                              "followup/native-grouped-runner/payload.bin"]},
             "files": dict(sorted(files.items())),
             "source_build": {"D_stage_count": d_info["remaining_stage_count"],
                              "E_stage_count": len(e_items),
                              "D_writers_match_frozen_v7": True,
                              "E_data_sha256": e_info["GCFIXE_sha256"]},
             "scope": "transferable offline package; emulator runner only"}
    (package / "manifest.json").write_text(json.dumps(index, indent=2) + "\n")
    output_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED,
                         compresslevel=9) as archive:
        for path in sorted(package.rglob("*")):
            if not path.is_file():
                continue
            name = path.relative_to(package).as_posix()
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED,
                             compresslevel=9)
    summary = {"zip": str(output_zip), "zip_sha256": digest(output_zip.read_bytes()),
               "input_user_backups": len(backups),
               "D_stages": len(d_items), "E_stages": len(e_items),
               "followup_modules": len(modules),
               "source_build_dir": str(work),
               "physical_dispatch_enabled": PHYSICAL_DISPATCH_ENABLED}
    (work / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-zip", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.output_zip), indent=2))
