"""Rebuild the pinned portable v7 release from a clean relocated source tree.

Owner inputs and the authorized OS bundle are explicit arguments. No USB or
emulator is used. The output is disposable and must not already exist.
"""

from __future__ import annotations

import argparse
from io import BytesIO
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

from audit_launcher_registry import ROOT, BUNDLE_SHA256, audit
from build_v7_portable_release import EXPECTED, file_hash, load_seeds


ZIP_SHA256 = "8fda3bd47f57cc9bf82b98e64d95af83a942cd9fea48f05e70473b5225333951"
SOURCE_REF = "1e575814f06708eaac3faddf3fa75671c6a9bf4f"
RELEASE_PROVIDER = ROOT / "release-sources/archive_gc_icon_provider_v7.S"
RELEASE_PROVIDER_SHA256 = "dc44962e3e9b152cf39f62dcc33e895f8d6cac680c436938e2b7e0a9f78f71ac"


def checked_source_archive() -> bytes:
    result = subprocess.run(["git", "archive", "--format=tar", SOURCE_REF], cwd=ROOT,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    return result.stdout


def extract_source(raw: bytes, destination: Path) -> None:
    destination.mkdir()
    with tarfile.open(fileobj=BytesIO(raw), mode="r:") as archive:
        for member in archive:
            path = Path(member.name)
            if (path.is_absolute() or ".." in path.parts or member.issym() or
                    member.islnk() or not (member.isfile() or member.isdir())):
                raise RuntimeError("tracked source archive has unsafe entry")
            target = destination / path
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.extractfile(member) as source, target.open("wb") as output:
                    shutil.copyfileobj(source, output)


def replay(manifest: Path, bundle: Path, output: Path) -> dict:
    seeds = load_seeds(manifest)
    if file_hash(bundle) != BUNDLE_SHA256:
        raise RuntimeError("authorized local OS bundle SHA-256 differs")
    audited = audit(bundle)
    if file_hash(RELEASE_PROVIDER) != RELEASE_PROVIDER_SHA256:
        raise RuntimeError("pinned v7 icon provider source differs")
    source = checked_source_archive()
    if output.exists():
        raise RuntimeError("relocated replay output already exists")
    output.mkdir(parents=True)
    checkout = output / "checkout"
    extract_source(source, checkout)
    # Later provider experiments changed this shared source file. The v7 ZIP
    # needs its exact measured version, retained as tracked release source.
    provider = checkout / "payload/archive_gc_icon_provider.S"
    shutil.copyfile(RELEASE_PROVIDER, provider)
    if file_hash(provider) != RELEASE_PROVIDER_SHA256:
        raise RuntimeError("relocated v7 icon provider source differs")
    preserved = output / "owner-inputs"
    preserved.mkdir()
    manifest_rows = {}
    for name, path in seeds.items():
        copied = preserved / (name + path.suffix)
        shutil.copyfile(path, copied)
        if file_hash(copied) != EXPECTED[name]:
            raise RuntimeError(f"relocated preserved input changed: {name}")
        manifest_rows[name] = {"path": copied.name, "sha256": EXPECTED[name]}
    copied_bundle = preserved / bundle.name
    shutil.copyfile(bundle, copied_bundle)
    if file_hash(copied_bundle) != BUNDLE_SHA256:
        raise RuntimeError("relocated OS bundle changed")
    # The source builder's stock-image helper resolves this exact local path.
    # Supply the audited owner file inside the clean checkout explicitly.
    local_bundle = checkout / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    local_bundle.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(copied_bundle, local_bundle)
    if file_hash(local_bundle) != BUNDLE_SHA256:
        raise RuntimeError("relocated build OS bundle changed")
    relocated_manifest = preserved / "manifest.json"
    relocated_manifest.write_text(json.dumps({"format": "evo-v7-preserved-inputs-v1",
                                             "inputs": manifest_rows}, indent=2) + "\n",
                                  encoding="utf-8")
    build_dir = output / "release"
    process = subprocess.run([sys.executable,
                              str(checkout / "tools/build_v7_portable_release.py"),
                              "--manifest", str(relocated_manifest),
                              "--output", str(build_dir)], cwd=checkout,
                             capture_output=True, text=True)
    if process.returncode:
        raise RuntimeError("relocated v7 build failed: " + process.stderr[-1500:])
    built = json.loads(process.stdout)
    if (built["zip_sha256"] != ZIP_SHA256 or
            file_hash(build_dir / "evo-sdk-release-v7-portable.zip") != ZIP_SHA256):
        raise RuntimeError("relocated v7 ZIP differs from pinned release")
    summary = {"format": "evo-v7-relocated-replay-v1",
               "tracked_source_ref": SOURCE_REF,
               "os_bundle_sha256": audited["bundle_sha256"],
               "release_provider_sha256": RELEASE_PROVIDER_SHA256,
               "owner_inputs": len(seeds), "tracked_source_only": True,
               "portable_zip_sha256": ZIP_SHA256,
               "scope": "offline relocated source replay; no calculator or emulator",
               "output": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--os-bundle", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(replay(args.manifest.resolve(), args.os_bundle.resolve(),
                            args.output.resolve()), indent=2))


if __name__ == "__main__":
    main()
