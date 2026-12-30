"""Regenerate the measured v5 transfer wrappers and read-only probes offline.

The two installed flash fixtures are emulator output. This tool has no USB or
calculator writes and leaves an existing package untouched.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT
from build_resident_bundle_postflight import build as build_bundle_postflight
from build_resident_upgrade_postflight_c import build as build_upgrade_postflight
from build_resident_upgrade_status import build as build_status
from package_resident_bundle_transfer import build as build_wrappers
from rebuild_resident_v5 import (DATA_SHA256, HEADER_SHA256, SOURCE_SHA256,
                                 STAGES_SHA256, check_input, sha256,
                                 stage_digest)


UPGRADE_FLASH_SHA256 = "c1408afec97c2347da0bb55bc7343e327352015132f9f979651a433fae387514"
BUNDLE_FLASH_SHA256 = "8f1d1b57fda257f94d99776652248e54923816e4599eac7790365e83cdd49354"
PROBES = {
    "GDNEXT.py": "68fd3af5a1a14eb3d0179d4e4e7c793221c572320d92c51aa309063a81a4388c",
    "GCDPOST.py": "a809870fe6678b8ca826985d624d507b45266bf347bb664dd1b73d35b7f85323",
    "GCCPOST.py": "22e28fe7a46f4039565c91dec7db10b1b103211431527df893480af4d1337ef0",
}
WRAPPERS = {
    "EVSA": "07b5e346d4276f5471288b82c9f23cf1e366250f331d9eeb9e9679444b756b92",
    "EVSB": "3e07bb30f5e83d393ae330df9ec473f682fe3ae89a10c5a3fcc97fc2e4913b89",
    "EVSC": "927fab3576bc3000b38309bf2d06edc3710b05020a90a2c9a0029ed1b9838411",
    "EVSD": "45e8f54f962649e2587ac5e43f607bbb9615d3c4c7919205c30583be56696ae7",
    "EVCKPA": "78ed805e627972acdcf9cf0041cbb4fbe6bea94ccb2a1a3f7c543f867a3efb91",
}


def rebuild(source: Path, package: Path, upgrade_flash: Path,
            bundle_flash: Path, output: Path) -> dict:
    check_input(source, SOURCE_SHA256, "source")
    check_input(upgrade_flash, UPGRADE_FLASH_SHA256, "installed upgrade")
    check_input(bundle_flash, BUNDLE_FLASH_SHA256, "installed bundle")
    manifest = json.loads((package / "manifest.json").read_text(encoding="utf-8"))
    if (manifest.get("source_flash_sha256") != SOURCE_SHA256 or
            manifest.get("target_data_sha256") != DATA_SHA256 or
            manifest.get("target_header_sha256") != HEADER_SHA256 or
            sha256(package / "GCFIXD.data.bin") != DATA_SHA256 or
            sha256(package / "GCFIXD.header.bin") != HEADER_SHA256 or
            stage_digest(package, manifest, 41) != STAGES_SHA256):
        raise RuntimeError("upgrade package differs from measured v5 stages")
    if output.exists():
        raise RuntimeError(f"output already exists: {output}")

    build_status(output / "GDNEXT.py", package, source)
    build_upgrade_postflight(output / "GCDPOST.py", upgrade_flash, package)
    bundle_dir = output / "bundle"
    wrapped = build_wrappers(package, bundle_flash, bundle_dir)
    build_bundle_postflight(bundle_dir / "GCCPOST.py", bundle_flash,
                            package / "bundle")
    if ([item["name"] for item in wrapped["records"]] != list(WRAPPERS) or
            any(sha256(output / name) != digest for name, digest in PROBES.items()
                if name != "GCCPOST.py") or
            sha256(bundle_dir / "GCCPOST.py") != PROBES["GCCPOST.py"] or
            any(sha256(bundle_dir / f"{name}.8py2") != digest
                for name, digest in WRAPPERS.items())):
        raise RuntimeError("rebuilt v5 probes or wrappers differ from pinned bytes")
    return {"probes": list(PROBES), "wrappers": list(WRAPPERS),
            "output": str(output), "scope": "offline exact-fixture rebuild only"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--upgrade-flash", type=Path, required=True)
    parser.add_argument("--bundle-flash", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path,
                        help="keep regenerated files here; must not exist")
    args = parser.parse_args()
    if args.output_dir:
        result = rebuild(args.source, args.package, args.upgrade_flash,
                         args.bundle_flash, args.output_dir)
    else:
        (ROOT / ".build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="resident-v5-followup-",
                                         dir=ROOT / ".build") as temporary:
            result = rebuild(args.source, args.package, args.upgrade_flash,
                             args.bundle_flash, Path(temporary) / "work")
            result["output"] = "removed after verification"
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
