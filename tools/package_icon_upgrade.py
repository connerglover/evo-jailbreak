"""Copy the tested fourteen-record icon upgrade stages into deliver/.

Skips only the all-erased 1 KiB data stage. This does not contact hardware.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from audit_launcher_registry import ROOT


NAMES = {0: "ICON0.py", 1: "ICON1.py", 2: "ICON2.py",
         4: "ICONH.py", 5: "ICONB.py"}
ERASED_1024_SHA256 = hashlib.sha256(b"\xff" * 1024).hexdigest()


def package(source: Path, destination: Path) -> dict:
    manifest = json.loads(source.read_text(encoding="utf-8"))
    stages = manifest["stages"]
    if (manifest["diagnostic_line"] != "ARCHIVE 42 0 14 16524520" or
            not manifest["stacked_icon_upgrade"] or
            manifest["image"]["name"] != "EvoColor" or
            manifest["image"]["signature_tlv_present"] or
            manifest["custom_icon"] is None or
            [(s["index"], s["label"]) for s in stages] !=
            [(0, "data"), (1, "data"), (2, "data"), (3, "data"),
             (4, "holder-header"), (5, "boot-record")] or
            stages[3]["bytes"] != 1024 or
            stages[3]["content_sha256"] != ERASED_1024_SHA256):
        raise ValueError("not the guarded fourteen-record icon candidate")
    destination.mkdir(parents=True, exist_ok=True)
    packaged = []
    for stage in stages:
        if stage["index"] == 3:
            continue
        data = Path(stage["program"]).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest != stage["program_sha256"]:
            raise ValueError(f"stage {stage['index']} changed")
        target = destination / NAMES[stage["index"]]
        target.write_bytes(data)
        packaged.append({**stage, "program": target.relative_to(ROOT).as_posix(),
                         "program_sha256": digest})
    manifest["stages"] = packaged
    manifest["app_source"] = "payload/evo_color_app.c"
    manifest.pop("scratch_dir", None)
    manifest["omitted_all_erased_data_stage"] = 3
    output = destination / "IconUpgrade14.json"
    output.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "deliver")
    args = parser.parse_args()
    result = package(args.manifest.resolve(), args.output_dir.resolve())
    print(json.dumps({"layout": result["diagnostic_line"],
                      "files": [Path(stage["program"]).name for stage in result["stages"]],
                      "omitted_all_erased_data_stage": 3}, indent=2))


if __name__ == "__main__":
    main()
