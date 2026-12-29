"""Check the resident migration rejects stale, occupied, and out-of-order layouts."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT, audit
from build_resident_upgrade import SOURCE, DONOR, build
from validate_gc_fix14_guards import trial


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage-dir", type=Path)
    parser.add_argument("--source-flash", type=Path, default=SOURCE)
    args = parser.parse_args()
    output = Path(tempfile.mkdtemp(prefix="guest-resident-guards-",
                                   dir=ROOT / ".build"))
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    audit(bundle)
    stage_dir = args.stage_dir or output / "stages"
    manifest = (json.loads((stage_dir / "manifest.json").read_text(encoding="utf-8"))
                if args.stage_dir else build(args.source_flash, DONOR, stage_dir))
    source = args.source_flash.read_bytes()
    if hashlib.sha256(source).hexdigest() != manifest["source_flash_sha256"]:
        raise RuntimeError("source flash differs from stage manifest")
    start = manifest["target_data_vma"]
    old_header = manifest["target_header_vma"] + 4140
    occupied = bytearray(source)
    occupied[16 + start] = 0
    changed_old = bytearray(source)
    changed_old[16 + old_header - 4096 + 3000] ^= 1
    retire_file = Path(next(s["program"] for s in manifest["stages"]
                            if s["label"] == "retire-old-GCFIXB")).stem
    cases = {
        "occupied_target": (bytes(occupied), "stage-00-data"),
        "old_hook_changed": (bytes(changed_old), "stage-00-data"),
        "data_out_of_order": (source, "stage-01-data"),
        "retire_before_data": (source, retire_file),
    }
    results = {label: trial(output, label, image, stage, stage_dir)
               for label, (image, stage) in cases.items()}
    summary = {"output": str(output), "cases": results,
               "scope": "disposable emulator only"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
