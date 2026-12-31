"""Build the pinned v7 offline ZIP from an explicit checksum-gated seed set.

The manifest names owner-supplied local flash/export derivatives. Inputs are
never fetched or sent to a calculator. This is a fixture-bound emulator build.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil

from audit_launcher_registry import ROOT
from build_resident_v7 import build as build_v7, verify as verify_v7
from materialize_resident_v7 import materialize, pack, verify_local, verify_zip
from rebuild_resident_v6 import build as build_v6, verify as verify_v6


EXPECTED = {
    "source": "1e176a068dbcacd6e1b1117587823f5301b70b671ae38123df328cdac7c6c7eb",
    "donor": "27e621f9c9bc13bf1b1ad10242deb49a15fa0a9a0cb182973bbfed93f3df7a73",
    "v6_d": "a99b5bfb0c9bc8fe219666deac7c0805aceb5dbc34892ca184aa28a6ccb52f98",
    "v6_c": "9434c5f838a3b3b6fbaa35809eb47444c95b20cb6bdb1bb796587f943aadc751",
    "v6_zip": "9bea69ac09b13f122c40c5ec45188eba7cbbd0f693e108bfa923d30f085faafe",
    "v6_wrapper_manifest": "fcf7411f26a302bc03ee58f2c54d5959ee2b4716f4b7b84a2259c08058020fda",
    "v6_EVSA": "a6449408236ba194a3128ea51d846ae42dcec667539fd9c03ce3937f9da5ecd7",
    "v6_EVSB": "f3433a89fb6ca76a78bb9df33e18f1fe5b8be84ca51814c421ce9b3b4ada0ef2",
    "v6_EVSC": "40d610ee940be6a1df84f0ff5cff4e9aa17ead6b455167ef0bd94fb3c892692c",
    "v6_EVSD": "ac402d17fa6ce4e881c934ff9bc7fae36a56f85cdee3ffbf5831359be3a75349",
    "v6_EVCKPA": "78ed805e627972acdcf9cf0041cbb4fbe6bea94ccb2a1a3f7c543f867a3efb91",
    "v7_d": "7e0fc72cfce964684524c40406017b06107702ff2be5b4140105c14f0972fa0e",
    "v7_c": "e40a8ff7be84763ba2d28a296580bdfc7616fa2e20b7d6128f100b690b5e05a2",
}
V7_INDEX_SHA256 = "aee30b4ce2a4b88cc8c4dc594166ce47e975e5266cb5f6bf7436258176174e19"
ORDER = ("EVSA", "EVSB", "EVSC", "EVSD", "EVCKPA")


def file_hash(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def load_seeds(manifest_path: Path) -> dict[str, Path]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    listed = manifest.get("inputs")
    if manifest.get("format") != "evo-v7-preserved-inputs-v1" or \
            not isinstance(listed, dict) or set(listed) != set(EXPECTED):
        raise RuntimeError("v7 preserved-input manifest format or names differ")
    resolved = {}
    for name, expected in EXPECTED.items():
        row = listed[name]
        if not isinstance(row, dict) or set(row) != {"path", "sha256"} or \
                row["sha256"] != expected or not isinstance(row["path"], str):
            raise RuntimeError(f"v7 preserved input declaration differs: {name}")
        path = Path(row["path"])
        if not path.is_absolute():
            path = manifest_path.parent / path
        path = path.resolve()
        if not path.is_file() or file_hash(path) != expected:
            raise RuntimeError(f"v7 preserved input missing or changed: {name}")
        resolved[name] = path
    return resolved


def normalized_wrappers(seeds: dict[str, Path], destination: Path) -> Path:
    destination.mkdir()
    manifest = json.loads(seeds["v6_wrapper_manifest"].read_text(encoding="utf-8"))
    records = manifest.get("records")
    if (not isinstance(records, list) or len(records) != len(ORDER) or
            {row.get("name") for row in records} != set(ORDER)):
        raise RuntimeError("v6 wrapper manifest rows differ")
    for row in records:
        name = row["name"]
        source = seeds[f"v6_{name}"]
        if row.get("wrapper_sha256") != file_hash(source):
            raise RuntimeError(f"v6 wrapper manifest hash differs: {name}")
        target = destination / f"{name}.8py2"
        shutil.copyfile(source, target)
        row["wrapper"] = str(target)
    (destination / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n",
                                                encoding="utf-8")
    return destination


def build(manifest_path: Path, output: Path) -> dict:
    seeds = load_seeds(manifest_path)
    if output.exists():
        raise RuntimeError("portable output already exists; inspect before rebuilding")
    output.mkdir(parents=True)
    v6, v7 = output / "source-v6", output / "source-v7"
    wrappers = normalized_wrappers(seeds, output / "v6-wrappers")
    build_v6(seeds["source"], seeds["donor"], v6)
    verify_v6(v6)
    build_v7(v6, seeds["source"], seeds["v6_d"], seeds["v6_c"],
             wrappers, v7, seeds["v6_zip"])
    verify_v7(v7)
    if file_hash(v7 / "v7-index.json") != V7_INDEX_SHA256:
        raise RuntimeError("portable v7 source index differs from pinned build")
    package_root = output / "package-root"
    materialize(v7, seeds["source"], seeds["v7_d"], seeds["v7_c"], package_root)
    verified = verify_local(package_root)
    archive = output / "evo-sdk-release-v7-portable.zip"
    packed = pack(archive, package_root)
    verify_zip(archive)
    result = {"format": "evo-v7-portable-build-v1",
              "input_manifest_sha256": file_hash(manifest_path),
              "input_sha256": EXPECTED,
              "source_index_sha256": V7_INDEX_SHA256,
              "zip_sha256": packed["sha256"],
              "package_files": verified["files"],
              "zip": str(archive),
              "scope": "fixture-bound emulator package; no hardware validation"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    return result


def write_template(path: Path) -> dict:
    if path.exists():
        raise RuntimeError("preserved-input template already exists")
    path.parent.mkdir(parents=True, exist_ok=True)
    template = {"format": "evo-v7-preserved-inputs-v1",
                "inputs": {name: {"path": "", "sha256": expected}
                           for name, expected in EXPECTED.items()}}
    path.write_text(json.dumps(template, indent=2) + "\n", encoding="utf-8")
    return {"template": str(path), "inputs": len(EXPECTED)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--write-template", type=Path)
    args = parser.parse_args()
    if args.write_template:
        if args.manifest or args.output:
            parser.error("--write-template takes no build inputs")
        result = write_template(args.write_template.resolve())
    else:
        if not args.manifest or not args.output:
            parser.error("build needs --manifest and --output")
        result = build(args.manifest.resolve(), args.output.resolve())
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
