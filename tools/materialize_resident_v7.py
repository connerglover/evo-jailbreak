"""Materialize and verify the offline v7 resident SDK candidate ZIP.

The CLI has no transfer or install mode. All outputs live under ignored .build.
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
from build_resident_v7 import SOURCE_SHA256, V6_C_SHA256, verify as verify_build


STAGE_NAME = "resident-distinct-postgc-candidate-v7"
BUNDLE_NAME = "resident-bundle-usb-v7"
INDEX_NAME = "resident-v7-local-index.json"
LOCAL_INDEX = ROOT / ".build" / INDEX_NAME
ORDER = ["EVCKPA", "EVSB", "EVSC", "EVSD", "EVSA"]


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def materialize(build_dir: Path, source_flash: Path, installed_d: Path,
                installed_c: Path, package_root: Path = ROOT) -> dict:
    verify_build(build_dir)
    source, d_image, c_image = (path.read_bytes() for path in
                                (source_flash, installed_d, installed_c))
    if digest(source) != SOURCE_SHA256:
        raise RuntimeError("v7 source flash changed")
    staged = json.loads((build_dir / "candidate/manifest.json").read_text(
        encoding="utf-8"))
    bundled = json.loads((build_dir / "candidate/bundle/manifest.json").read_text(
        encoding="utf-8"))
    wrappers = json.loads((build_dir / "wrappers/manifest.json").read_text(
        encoding="utf-8"))
    hooks = [entry for entry in entries(d_image)
             if entry.name == "GCFIXD" and entry.status == 255 and entry.length == 12288]
    if (len(hooks) != 1 or
            digest(d_image[16 + hooks[0].data:16 + hooks[0].header]) !=
            staged["target_data_sha256"] or
            d_image[16 + 0x380000:16 + 0x680000] != source[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("guest GCFIXD does not match v7 stages")
    final = [entry for entry in entries(c_image)
             if entry.name == "GCFIXC" and entry.status == 255 and entry.length == 6144]
    if (len(final) != 1 or
            digest(c_image[16 + final[0].data:16 + final[0].header]) !=
            bundled["new_data_sha256"] or
            c_image[16 + 0x380000:16 + 0x680000] != source[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("guest GCFIXC does not match v7 grouped record")
    if wrappers["transfer_order"] != ORDER:
        raise RuntimeError("v7 checkpoint-first wrapper order changed")
    index_path = package_root / ".build" / INDEX_NAME
    stage_dir = package_root / ".build" / STAGE_NAME
    bundle_dir = package_root / ".build" / BUNDLE_NAME
    if stage_dir.exists() or bundle_dir.exists() or index_path.exists():
        raise RuntimeError("v7 package already exists; inspect before rebuilding")
    stage_dir.mkdir(parents=True)
    (stage_dir / "bundle").mkdir()
    bundle_dir.mkdir()
    for name in ("GCFIXD.data.bin", "GCFIXD.header.bin"):
        shutil.copyfile(build_dir / "candidate" / name, stage_dir / name)
    for item in staged["stages"]:
        prior = Path(item["program"])
        target = stage_dir / prior.name
        shutil.copyfile(prior, target)
        item["program"] = f".build\\{STAGE_NAME}\\{target.name}"
    write_json(stage_dir / "manifest.json", staged)
    for name in ("GCFIXC.data.bin", "GCFIXC.header.bin", "EVSA-gated.c"):
        shutil.copyfile(build_dir / "candidate/bundle" / name,
                        stage_dir / "bundle" / name)
    for item in bundled["modules"]:
        prior = Path(item["file"])
        target = stage_dir / "bundle" / f"{item['name']}.py"
        shutil.copyfile(prior, target)
        item["file"] = f".build\\{STAGE_NAME}\\bundle\\{target.name}"
    bundled["output"] = f".build\\{STAGE_NAME}\\bundle"
    write_json(stage_dir / "bundle/manifest.json", bundled)
    build_status(stage_dir / "GDNEXT.py", stage_dir, source_flash)
    build_upgrade_postflight(stage_dir / "GCDPOST.py", installed_d, stage_dir)
    by_name = {item["name"]: item for item in wrappers["records"]}
    records = []
    for name in ORDER:
        prior = Path(by_name[name]["wrapper"])
        target = bundle_dir / f"{name}.8py2"
        shutil.copyfile(prior, target)
        if digest(target.read_bytes()) != by_name[name]["wrapper_sha256"]:
            raise RuntimeError(f"{name} wrapper changed")
        found = [entry for entry in entries(c_image)
                 if entry.name == name and entry.status == 255 and entry.type_id == 17]
        if len(found) != 1:
            raise RuntimeError(f"guest final lacks one active {name} module")
        saved = found[0]
        records.append({"name": name,
                        "wrapper": f".build\\{BUNDLE_NAME}\\{target.name}",
                        "wrapper_sha256": digest(target.read_bytes()),
                        "archive_length": saved.length,
                        "archive_data_sha256": digest(c_image[
                            16 + saved.data:16 + saved.data + saved.length]),
                        "archive_header_sha256": digest(c_image[
                            16 + saved.header:16 + saved.header + 44])})
    write_json(bundle_dir / "manifest.json", {
        "target": "GCFIXD to GCFIXC", "source_hook_data_sha256":
        staged["target_data_sha256"], "source_hook_header_sha256":
        staged["target_header_sha256"], "guest_fixture_sha256": digest(c_image),
        "transfer_order": ORDER, "records": records,
        "scope": "offline emulator candidate; hardware modes disabled",
    })
    build_bundle_postflight(bundle_dir / "GCCPOST.py", installed_c,
                            stage_dir / "bundle")
    files = {}
    for directory in (stage_dir, bundle_dir):
        for path in sorted(directory.rglob("*")):
            if path.is_file() and path.suffix in (".py", ".bin", ".json", ".8py2", ".c"):
                files[path.relative_to(package_root).as_posix()] = digest(path.read_bytes())
    result = {"format": "evo-resident-v7-local-package",
              "source_build_index_sha256": digest((build_dir / "v7-index.json").read_bytes()),
              "source_flash_sha256": digest(source),
              "guest_installed_d_sha256": digest(d_image),
              "guest_installed_c_sha256": digest(c_image),
              "stage_package": (str(stage_dir) if package_root == ROOT else
                                f".build/{STAGE_NAME}"),
              "bundle_package": (str(bundle_dir) if package_root == ROOT else
                                 f".build/{BUNDLE_NAME}"),
              "stage_count": len(staged["stages"]), "transfer_order": ORDER,
              "files": files,
              "scope": "local emulator candidate; no hardware transfer or install mode"}
    write_json(index_path, result)
    return result


def verify_local(package_root: Path = ROOT) -> dict:
    index_path = package_root / ".build" / INDEX_NAME
    index = json.loads(index_path.read_text(encoding="utf-8"))
    files = index.get("files")
    if (index.get("format") != "evo-resident-v7-local-package" or
            index.get("stage_count") != 41 or index.get("transfer_order") != ORDER or
            not isinstance(files, dict) or len(files) < 61):
        raise RuntimeError("v7 local package index differs")
    allowed = (f".build/{STAGE_NAME}/", f".build/{BUNDLE_NAME}/")
    for name, expected in files.items():
        path = Path(name)
        if (not name.startswith(allowed) or path.is_absolute() or
                ".." in path.parts or digest((package_root / path).read_bytes()) != expected):
            raise RuntimeError(f"v7 local file differs: {name}")
    stage = json.loads((package_root / ".build" / STAGE_NAME / "manifest.json").read_text())
    bundle = json.loads((package_root / ".build" / BUNDLE_NAME / "manifest.json").read_text())
    if (stage["target_data_sha256"] != bundle["source_hook_data_sha256"] or
            bundle["transfer_order"] != ORDER or
            len(stage["stages"]) != 41 or len(bundle["records"]) != 5):
        raise RuntimeError("v7 stages or wrappers disagree")
    for item in stage["stages"]:
        if digest((package_root / item["program"]).read_bytes()) != item["program_sha256"]:
            raise RuntimeError(f"v7 stage {item['index']} changed")
    for item in bundle["records"]:
        if digest((package_root / item["wrapper"]).read_bytes()) != item["wrapper_sha256"]:
            raise RuntimeError(f"v7 wrapper {item['name']} changed")
    return {"files": len(files), "stages": 41, "transfer_order": ORDER,
            "scope": index["scope"]}


def pack(output: Path, package_root: Path = ROOT) -> dict:
    verified = verify_local(package_root)
    if output.exists():
        raise RuntimeError(f"v7 ZIP already exists: {output}")
    index_path = package_root / ".build" / INDEX_NAME
    index = json.loads(index_path.read_text(encoding="utf-8"))
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in [INDEX_NAME, *sorted(index["files"])]:
            raw = index_path.read_bytes() if name == INDEX_NAME else (package_root / name).read_bytes()
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, raw)
    verify_zip(output)
    return {"zip": str(output), "sha256": digest(output.read_bytes()), **verified}


def verify_zip(path: Path) -> dict:
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or names.count(INDEX_NAME) != 1:
            raise RuntimeError("v7 ZIP index or duplicate entries differ")
        index = json.loads(archive.read(INDEX_NAME))
        files = index.get("files")
        if (index.get("format") != "evo-resident-v7-local-package" or
                index.get("stage_count") != 41 or
                index.get("transfer_order") != ORDER or
                not isinstance(files, dict) or set(names) != set(files) | {INDEX_NAME}):
            raise RuntimeError("v7 ZIP contents differ")
        allowed = (f".build/{STAGE_NAME}/", f".build/{BUNDLE_NAME}/")
        for name, expected in files.items():
            path_in_zip = Path(name)
            if (not name.startswith(allowed) or path_in_zip.is_absolute() or
                    ".." in path_in_zip.parts or digest(archive.read(name)) != expected):
                raise RuntimeError(f"v7 ZIP artifact differs: {name}")
    return {"zip": str(path), "sha256": digest(path.read_bytes()),
            "files": len(files), "scope": index["scope"]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=Path)
    parser.add_argument("--package-root", type=Path, default=ROOT)
    parser.add_argument("--source-flash", type=Path)
    parser.add_argument("--installed-d", type=Path)
    parser.add_argument("--installed-c", type=Path)
    parser.add_argument("--verify-local", action="store_true")
    parser.add_argument("--pack-local", type=Path)
    parser.add_argument("--verify-zip", type=Path)
    args = parser.parse_args()
    package_root = args.package_root.resolve()
    modes = [args.verify_local, bool(args.pack_local), bool(args.verify_zip)]
    if sum(modes) > 1:
        parser.error("select one verification or packing mode")
    if any(modes):
        if any((args.build_dir, args.source_flash, args.installed_d, args.installed_c)):
            parser.error("verification and packing take no build inputs")
        result = (pack(args.pack_local.resolve(), package_root) if args.pack_local else
                  verify_zip(args.verify_zip.resolve()) if args.verify_zip else
                  verify_local(package_root))
    else:
        if not all((args.build_dir, args.source_flash, args.installed_d,
                    args.installed_c)):
            parser.error("materialization needs build, source, and both guest flashes")
        result = materialize(args.build_dir.resolve(), args.source_flash.resolve(),
                             args.installed_d.resolve(), args.installed_c.resolve(),
                             package_root)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
