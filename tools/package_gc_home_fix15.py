"""Package the guarded GCFIXB stages and read-only physical preflights."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT
from build_archive_chain_probe import build as build_chain_probe
from build_gc_fix14 import build as build_stages
from build_gc_fix_postflight14 import build as build_postflight
from build_gc_fix_probe14 import build as build_old_probe
from build_gc_home_fix15 import PHYSICAL_ORDER
from build_gc_home_fix15_status import build as build_status


NAMES = ("GB0.py", "GB1.py", "GB2.py", "GB3.py", "GBR.py",
         "GBT.py", "GBH.py")


def package(source_flash: Path, output: Path) -> dict:
    output = output.resolve()
    scratch = Path(tempfile.mkdtemp(prefix="gc-home-fix15-package-",
                                    dir=ROOT / ".build"))
    manifest = build_stages(source_flash.resolve(), scratch / "stages",
                            PHYSICAL_ORDER)
    if (len(manifest["stages"]) != len(NAMES) or
            manifest["old_record_vma"] != "0x00fc08e8" or
            manifest["new_record_fnv1a32"] != "0x3b3f6da3"):
        raise RuntimeError("GCFIXB replacement metadata changed")
    output.mkdir(parents=True, exist_ok=True)
    for stage, name in zip(manifest["stages"], NAMES, strict=True):
        target = output / name
        generated = Path(stage["program"])
        if target.exists():
            if target.read_bytes() != generated.read_bytes():
                raise RuntimeError(f"existing packaged stage {name} differs")
        else:
            shutil.copyfile(generated, target)
        if hashlib.sha256(target.read_bytes()).hexdigest() != stage["program_sha256"]:
            raise RuntimeError(f"packaged stage {name} changed")
        stage["program"] = str(target.relative_to(ROOT))

    span = output / "GBSPAN.py"
    span_length, span_digest = build_chain_probe(span, span=4140)
    old = build_old_probe(output / "GBOLD.py", record_data=0x00FBF8E8,
                          expected_fnv=PHYSICAL_ORDER.old_record_fnv,
                          label="GBOLD")
    post = build_postflight(output / "GBPOST.py", PHYSICAL_ORDER.old_header,
                            new_header=PHYSICAL_ORDER.free_header,
                            record_fnv=0x3B3F6DA3, label="GBPOST")
    status = build_status(
        output / "GBSTAT.py",
        expected_data_sha256=manifest["new_data_sha256"],
        expected_header_sha256=manifest["new_header_sha256"])
    manifest["preflight"] = [
        {"program": str(span.relative_to(ROOT)),
         "program_sha256": span_digest,
         "native_bytes": span_length,
         "expected_line": "ARCHCHAIN 42 0 15 14 16513212"},
        {"program": str(Path(old["program"]).relative_to(ROOT)),
         "program_sha256": old["program_sha256"],
         "expected_line": old["expected_line"]},
    ]
    manifest["postflight"] = {
        "program": str(Path(post["program"]).relative_to(ROOT)),
        "program_sha256": post["program_sha256"],
        "expected_line": post["expected_line"],
    }
    manifest["stage_status"] = {
        "program": str(Path(status["program"]).relative_to(ROOT)),
        "program_sha256": status["program_sha256"],
        "expected_after_GB0": status["expected_after_GB0"],
    }
    manifest["scope"] = ("guest-emulator validated physical-order GCFIXB candidate; "
                         "require both read-only physical preflights before GB0")
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n",
                                          encoding="utf-8")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_flash", type=Path)
    parser.add_argument("--output-dir", type=Path,
                        default=ROOT / "deliver/GcHomeFix15")
    args = parser.parse_args()
    print(json.dumps(package(args.source_flash, args.output_dir), indent=2))
