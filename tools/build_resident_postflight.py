"""Build a read-only postflight for a measured 12 KiB resident migration."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from audit_launcher_registry import ROOT
from build_gc_fix_postflight14 import build as build_probe
from build_segmented_app_installer import fnv1a


PACKAGE = ROOT / ".build/resident-upgrade-postgc-candidate"
OLD_HEADER = 16521492
NEW_HEADER = 16517352


def build(output: Path, package: Path = PACKAGE) -> dict:
    manifest = json.loads((package / "manifest.json").read_text(encoding="utf-8"))
    name = manifest.get("target_name", "GCFIXB")
    if name not in ("GCFIXB", "GCFIXD"):
        raise RuntimeError("unsupported resident postflight name")
    data = (package / f"{name}.data.bin").read_bytes()
    header = (package / f"{name}.header.bin").read_bytes()
    if (len(data) != 12288 or len(header) != 44 or
            manifest["target_header_vma"] != NEW_HEADER or
            manifest["source_record_fnv"] != "0x3b3f6da3"):
        raise RuntimeError("postflight package is not the measured resident upgrade")
    result = build_probe(output, old_header=OLD_HEADER, new_header=NEW_HEADER,
                         record_fnv=fnv1a(data + header), new_length=len(data),
                         label="GCDPOST" if name == "GCFIXD" else "GCRPOST")
    result["scope"] = "read-only exact-layout postflight; no flash writes"
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "deliver/GCRPOST.py")
    parser.add_argument("--package", type=Path, default=PACKAGE)
    args = parser.parse_args()
    print(json.dumps(build(args.output.resolve(), args.package.resolve()), indent=2))
