"""Build a compact, read-only GCFIXD postflight from an exact guest install."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build_resident_bundle_postflight import build_exact_probe


def build(output: Path, fixture: Path, package: Path) -> dict:
    flash = fixture.read_bytes()
    manifest = json.loads((package / "manifest.json").read_text(encoding="utf-8"))
    old = [e for e in entries(flash) if e.name == "GCFIXB" and e.length == 4096]
    new = [e for e in entries(flash) if e.name == "GCFIXD" and e.length == 12288]
    if (len(old) != 1 or old[0].status != 0 or len(new) != 1 or
            new[0].status != 255 or manifest["target_name"] != "GCFIXD" or
            new[0].data != manifest["target_data_vma"] or
            new[0].header != manifest["target_header_vma"]):
        raise RuntimeError("fixture is not the completed GCFIXD install")
    data = flash[16 + new[0].data:16 + new[0].data + new[0].length]
    header = flash[16 + new[0].header:16 + new[0].header + 44]
    if (hashlib.sha256(data).hexdigest() != manifest["target_data_sha256"] or
            hashlib.sha256(header).hexdigest() != manifest["target_header_sha256"]):
        raise RuntimeError("installed record differs from package")
    result = build_exact_probe(output, data, header, new[0].data,
                               old[0].header + 4, new[0].header + 4)
    result["fixture_sha256"] = hashlib.sha256(flash).hexdigest()
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--fixture", type=Path, required=True)
    parser.add_argument("--package", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.output, args.fixture, args.package), indent=2))
