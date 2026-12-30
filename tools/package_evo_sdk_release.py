"""Pack or verify the measured v4 installer files for a local SDK checkout.

The output contains generated installer code and hardware screen references.
Keep it local; source flash, OS bundles, and user variable backups are omitted.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import tempfile
import zipfile

from audit_launcher_registry import ROOT
from run_resident_bundle_usb import PACKAGES as BUNDLE_PROFILES, check_package
from run_resident_distinct_usb import (FILE_MANAGER_REFERENCE,
                                       NATIVE42_REFERENCE,
                                       PACKAGES as STAGE_PROFILES,
                                       POSTFLIGHT_REFERENCE, REFERENCE_SHA256,
                                       load_package)
from usb_client import CLIENT_COMMIT, CLIENT_SHA256


INDEX = "evo-sdk-release-v5.json"
DEFAULT_OUTPUT = ROOT / ".build/evo-sdk-release-v5.zip"
VERSIONS = ("v4", "v5")


def package_paths(version: str) -> tuple[Path, Path, str]:
    if version not in VERSIONS:
        raise RuntimeError(f"unsupported SDK release version: {version}")
    return (ROOT / f".build/resident-distinct-postgc-candidate-{version}",
            ROOT / f".build/resident-bundle-usb-{version}",
            f"evo-sdk-release-{version}.json")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def relative_file(path: Path) -> str:
    path = path.resolve()
    if not path.is_file() or not path.is_relative_to(ROOT):
        raise RuntimeError(f"missing or external release file: {path}")
    relative = path.relative_to(ROOT).as_posix()
    if not relative.startswith(".build/"):
        raise RuntimeError(f"unexpected release path: {relative}")
    return relative


def declared_files(version: str = "v5") -> tuple[dict, list[str]]:
    stage_package, bundle_package, _ = package_paths(version)
    stage, _, _ = load_package(stage_package)
    bundle, _ = check_package(bundle_package)
    paths = [stage_package / "manifest.json", stage_package / "GCFIXD.data.bin",
             stage_package / "GCFIXD.header.bin", stage_package / "GDNEXT.py",
             stage_package / "GCDPOST.py", bundle_package / "manifest.json",
             bundle_package / "GCCPOST.py", FILE_MANAGER_REFERENCE,
             NATIVE42_REFERENCE, POSTFLIGHT_REFERENCE]
    paths.extend(ROOT / item["program"].replace("\\", "/")
                 for item in stage["stages"])
    paths.extend(ROOT / item["wrapper"].replace("\\", "/")
                 for item in bundle["records"])
    for label, path in (("file_manager", FILE_MANAGER_REFERENCE),
                        ("native42", NATIVE42_REFERENCE),
                        ("postflight", POSTFLIGHT_REFERENCE)):
        if not path.is_file() or digest(path.read_bytes()) != REFERENCE_SHA256[label]:
            raise RuntimeError(f"{label} hardware screen reference differs")
    names = sorted({relative_file(path) for path in paths})
    if len(stage["stages"]) != 41 or len(bundle["records"]) != 5:
        raise RuntimeError("measured v4 stage or wrapper count changed")
    return stage, names


def pack(output: Path = DEFAULT_OUTPUT, *, version: str = "v5") -> dict:
    stage, names = declared_files(version)
    _, _, index_name = package_paths(version)
    files = {name: (ROOT / name).read_bytes() for name in names}
    index = {"format": f"evo-sdk-local-{version}", "target_os": "7.1.0.4421",
             "source_hook_fnv": stage["source_record_fnv"],
             "usb_client_commit": CLIENT_COMMIT,
             "usb_client_sha256": CLIENT_SHA256,
             "contents": {name: {"bytes": len(data), "sha256": digest(data)}
                          for name, data in files.items()},
             "scope": "local offline installer artifact; no calculator write"}
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent, prefix="evo-sdk-release-",
                                     suffix=".tmp", delete=False) as tmp:
        temporary = Path(tmp.name)
    try:
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as zip_file:
            def fixed_write(name: str, data: bytes) -> None:
                info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                zip_file.writestr(info, data)

            fixed_write(index_name, (json.dumps(index, indent=2) + "\n").encode())
            for name, data in files.items():
                fixed_write(name, data)
        verify(temporary)
        os.replace(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)
    return {"zip": str(output), "sha256": digest(output.read_bytes()),
            "files": len(files), "bytes": output.stat().st_size,
            "scope": index["scope"]}


def verify(path: Path) -> dict:
    with zipfile.ZipFile(path) as zip_file:
        names = zip_file.namelist()
        index_names = [name for name in names
                       if name in {f"evo-sdk-release-{v}.json" for v in VERSIONS}]
        if len(names) != len(set(names)) or len(index_names) != 1:
            raise RuntimeError("release has missing or duplicate index")
        index_name = index_names[0]
        version = index_name.removeprefix("evo-sdk-release-").removesuffix(".json")
        stage_package, bundle_package, _ = package_paths(version)
        index = json.loads(zip_file.read(index_name))
        contents = index.get("contents")
        if (index.get("format") != f"evo-sdk-local-{version}" or
                index.get("target_os") != "7.1.0.4421" or
                index.get("usb_client_commit") != CLIENT_COMMIT or
                index.get("usb_client_sha256") != CLIENT_SHA256 or
                not isinstance(contents, dict) or set(names) != set(contents) | {index_name}):
            raise RuntimeError("release index differs")
        stage_manifest = stage_package.relative_to(ROOT).as_posix() + "/manifest.json"
        bundle_manifest = bundle_package.relative_to(ROOT).as_posix() + "/manifest.json"
        if (contents.get(stage_manifest, {}).get("sha256") !=
                STAGE_PROFILES[stage_package.name]["manifest"] or
                contents.get(bundle_manifest, {}).get("sha256") !=
                BUNDLE_PROFILES[bundle_package.name]["manifest"]):
            raise RuntimeError("release package manifests differ from pinned bytes")
        for name, expected in contents.items():
            posix = PurePosixPath(name)
            if (not name.startswith(".build/") or posix.is_absolute() or
                    ".." in posix.parts or "\\" in name):
                raise RuntimeError(f"unsafe release path: {name}")
            data = zip_file.read(name)
            if len(data) != expected["bytes"] or digest(data) != expected["sha256"]:
                raise RuntimeError(f"release file differs: {name}")
        for label, name in (("file_manager", ".build/usb-control/before-gb1a.png"),
                            ("native42", ".build/usb-control/after-gb1a.png"),
                            ("postflight", ".build/resident-bundle-postflight-1kj2fwji/installed.png")):
            if contents[name]["sha256"] != REFERENCE_SHA256[label]:
                raise RuntimeError(f"{label} reference hash differs")
    return {"zip": str(path), "version": version,
            "sha256": digest(path.read_bytes()),
            "files": len(contents), "scope": "offline integrity check"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--version", choices=VERSIONS, default="v5")
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.verify) if args.verify else
                     pack(args.output, version=args.version), indent=2))


if __name__ == "__main__":
    main()
