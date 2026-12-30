"""Assemble local v6 stage, probe, and Archive-transfer packages.

Both inputs are disposable guest-install emulator outputs. This writes only
ignored .build files and never connects to a calculator.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build_resident_bundle_postflight import build as build_bundle_postflight
from build_resident_upgrade_postflight_c import build as build_upgrade_postflight
from build_resident_upgrade_status import build as build_status
from package_resident_bundle_transfer import build as build_wrappers
from rebuild_resident_v6 import SOURCE_SHA256, verify as verify_build
from run_resident_bundle_usb import PACKAGES as BUNDLE_PROFILES, check_package
from run_resident_distinct_usb import PACKAGES as STAGE_PROFILES, load_package


STAGE_NAME = "resident-distinct-postgc-candidate-v6"
BUNDLE_NAME = "resident-bundle-usb-v6"
LOCAL_INDEX = ROOT / ".build/resident-v6-local-index.json"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def materialize(build_dir: Path, source_flash: Path, installed_d: Path,
                installed_c: Path) -> dict:
    verify_build(build_dir)
    if digest(source_flash.read_bytes()) != SOURCE_SHA256:
        raise RuntimeError("source flash differs from v6 candidate")
    stage_dir = ROOT / ".build" / STAGE_NAME
    bundle_dir = ROOT / ".build" / BUNDLE_NAME
    if stage_dir.exists() or bundle_dir.exists():
        raise RuntimeError("v6 local package exists; inspect it before rebuilding")
    source_stage = build_dir / "candidate"
    source_bundle = source_stage / "bundle"
    stage = json.loads((source_stage / "manifest.json").read_text(
        encoding="utf-8"))
    grouped = json.loads((source_bundle / "manifest.json").read_text(
        encoding="utf-8"))
    installed = installed_d.read_bytes()
    hooks = [entry for entry in entries(installed)
             if entry.name == "GCFIXD" and entry.status == 255 and
             entry.length == 12288]
    if (len(hooks) != 1 or
            digest(installed[16 + hooks[0].data:16 + hooks[0].header]) !=
            stage["target_data_sha256"]):
        raise RuntimeError("GCFIXD guest install differs from v6 candidate")
    completed = installed_c.read_bytes()
    final = [entry for entry in entries(completed)
             if entry.name == "GCFIXC" and entry.status == 255 and
             entry.length == 6144]
    if (len(final) != 1 or
            digest(completed[16 + final[0].data:16 + final[0].header]) !=
            grouped["new_data_sha256"]):
        raise RuntimeError("GCFIXC guest install differs from v6 grouped image")
    stage_dir.mkdir(parents=True)
    (stage_dir / "bundle").mkdir()
    for name in ("GCFIXD.data.bin", "GCFIXD.header.bin"):
        shutil.copyfile(source_stage / name, stage_dir / name)
    for item in stage["stages"]:
        original = Path(item["program"])
        destination = stage_dir / original.name
        shutil.copyfile(original, destination)
        item["program"] = f".build\\{STAGE_NAME}\\{destination.name}"
    write_json(stage_dir / "manifest.json", stage)
    for name in ("GCFIXC.data.bin", "GCFIXC.header.bin"):
        shutil.copyfile(source_bundle / name, stage_dir / "bundle" / name)
    for item in grouped["modules"]:
        original = Path(item["file"])
        destination = stage_dir / "bundle" / original.name
        shutil.copyfile(original, destination)
        item["file"] = f".build\\{STAGE_NAME}\\bundle\\{destination.name}"
    grouped["output"] = f".build\\{STAGE_NAME}\\bundle"
    write_json(stage_dir / "bundle/manifest.json", grouped)
    build_status(stage_dir / "GDNEXT.py", stage_dir, source_flash)
    build_upgrade_postflight(stage_dir / "GCDPOST.py", installed_d, stage_dir)
    wrapped = build_wrappers(stage_dir, installed_c, bundle_dir)
    for record in wrapped["records"]:
        record["wrapper"] = f".build\\{BUNDLE_NAME}\\{record['name']}.8py2"
    write_json(bundle_dir / "manifest.json", wrapped)
    build_bundle_postflight(bundle_dir / "GCCPOST.py", installed_c,
                            stage_dir / "bundle")
    files = {}
    for directory in (stage_dir, bundle_dir):
        for path in sorted(directory.rglob("*")):
            if path.is_file() and path.suffix in (".py", ".bin", ".json", ".8py2"):
                files[path.relative_to(ROOT).as_posix()] = digest(path.read_bytes())
    result = {"format": "evo-resident-v6-local-package",
              "source_build_index_sha256": digest((build_dir / "v6-index.json").read_bytes()),
              "guest_installed_d_sha256": digest(installed),
              "guest_installed_c_sha256": digest(completed),
              "stage_package": str(stage_dir), "bundle_package": str(bundle_dir),
              "stage_count": len(stage["stages"]),
              "transfer_order": wrapped["transfer_order"],
              "files": files,
              "scope": "local emulator-verified candidate; physical preflight pending"}
    write_json(LOCAL_INDEX, result)
    return result


def verify_local() -> dict:
    index = json.loads(LOCAL_INDEX.read_text(encoding="utf-8"))
    files = index.get("files")
    if (index.get("format") != "evo-resident-v6-local-package" or
            index.get("stage_count") != 41 or
            index.get("transfer_order") != ["EVSA", "EVSB", "EVSC",
                                            "EVSD", "EVCKPA"] or
            not isinstance(files, dict) or len(files) != 61):
        raise RuntimeError("v6 local index differs")
    allowed = (f".build/{STAGE_NAME}/", f".build/{BUNDLE_NAME}/")
    for name, expected in files.items():
        path = Path(name)
        if (not name.startswith(allowed) or path.is_absolute() or
                ".." in path.parts or not isinstance(expected, str) or
                digest((ROOT / path).read_bytes()) != expected):
            raise RuntimeError(f"v6 local file differs: {name}")
    stages, _, order = load_package(ROOT / ".build" / STAGE_NAME)
    bundle, _ = check_package(ROOT / ".build" / BUNDLE_NAME)
    if len(order) != 41 or bundle["source_hook_data_sha256"] != \
            stages["target_data_sha256"]:
        raise RuntimeError("v6 stage and bundle profiles disagree")
    return {"files": len(files), "stages": len(order),
            "transfer_order": index["transfer_order"],
            "scope": index["scope"]}


def pack_local(output: Path) -> dict:
    verified = verify_local()
    if output.exists():
        raise RuntimeError(f"v6 ZIP already exists: {output}")
    index = json.loads(LOCAL_INDEX.read_text(encoding="utf-8"))
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in ["resident-v6-local-index.json", *sorted(index["files"])]:
            raw = LOCAL_INDEX.read_bytes() if name == "resident-v6-local-index.json" \
                else (ROOT / name).read_bytes()
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, raw)
    verify_zip(output)
    return {"zip": str(output), "sha256": digest(output.read_bytes()),
            **verified}


def verify_zip(path: Path) -> dict:
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or names.count(
                "resident-v6-local-index.json") != 1:
            raise RuntimeError("v6 ZIP index or entries differ")
        index = json.loads(archive.read("resident-v6-local-index.json"))
        files = index.get("files")
        if (index.get("format") != "evo-resident-v6-local-package" or
                index.get("stage_count") != 41 or
                not isinstance(files, dict) or len(files) != 61 or
                set(names) != set(files) | {"resident-v6-local-index.json"}):
            raise RuntimeError("v6 ZIP contents differ from index")
        allowed = (f".build/{STAGE_NAME}/", f".build/{BUNDLE_NAME}/")
        for name, expected in files.items():
            parts = Path(name).parts
            if (not name.startswith(allowed) or Path(name).is_absolute() or
                    ".." in parts or digest(archive.read(name)) != expected):
                raise RuntimeError(f"v6 ZIP file differs: {name}")
        stage = f".build/{STAGE_NAME}/"
        bundle = f".build/{BUNDLE_NAME}/"
        if (files[stage + "manifest.json"] !=
                STAGE_PROFILES[STAGE_NAME]["manifest"] or
                files[stage + "GCFIXD.data.bin"] !=
                STAGE_PROFILES[STAGE_NAME]["data"] or
                files[bundle + "manifest.json"] !=
                BUNDLE_PROFILES[BUNDLE_NAME]["manifest"]):
            raise RuntimeError("v6 ZIP differs from guarded controller profiles")
    return {"zip": str(path), "sha256": digest(path.read_bytes()),
            "files": len(files), "scope": index["scope"]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=Path)
    parser.add_argument("--source-flash", type=Path)
    parser.add_argument("--installed-d", type=Path)
    parser.add_argument("--installed-c", type=Path)
    parser.add_argument("--verify-local", action="store_true")
    parser.add_argument("--pack-local", type=Path)
    parser.add_argument("--verify-zip", type=Path)
    args = parser.parse_args()
    if sum(bool(item) for item in (args.verify_local, args.pack_local,
                                   args.verify_zip)) > 1:
        parser.error("select one verification or packing mode")
    if args.verify_local or args.pack_local or args.verify_zip:
        if args.build_dir or args.source_flash or args.installed_d or args.installed_c:
            parser.error("verification and packing take no build inputs")
        result = (pack_local(args.pack_local.resolve()) if args.pack_local else
                  verify_zip(args.verify_zip.resolve()) if args.verify_zip else
                  verify_local())
    else:
        if (not args.build_dir or not args.source_flash or not args.installed_d
                or not args.installed_c):
            parser.error("materialization needs build, source, and both installed flashes")
        result = materialize(args.build_dir.resolve(), args.source_flash.resolve(),
                             args.installed_d.resolve(),
                             args.installed_c.resolve())
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
