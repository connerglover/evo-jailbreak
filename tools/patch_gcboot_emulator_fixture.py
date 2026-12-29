"""Replace GCBOOT data in a disposable emulator flash for regression tests.

This host-side patch is never an installer. It requires the previously
validated GC SDK record and writes only the replacement data in a new file.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from build_gc_boot_record import build
from probe_current_icon_gc import records


OLD_DATA_SHA256 = "a178875ff0dc9f838a7e5e50a8a13f71945a3a4ece13fdd281a393bdd64139a1"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_flash", type=Path)
    parser.add_argument("output_flash", type=Path)
    args = parser.parse_args()
    source = args.source_flash.resolve()
    target = args.output_flash.resolve()
    if source == target or target.exists():
        parser.error("output must be a new path distinct from the source")
    image = bytearray(source.read_bytes())
    record = records(image)["GCBOOT"]
    start = 16 + record["data"]
    end = 16 + record["header"]
    old = bytes(image[start:end])
    if (record["status"] != 255 or record["length"] != 4096 or
            hashlib.sha256(old).hexdigest() != OLD_DATA_SHA256):
        raise RuntimeError("source is not the validated installed GCBOOT record")
    data, header, manifest = build(target.parent / "record-build", runner=True)
    if image[end:end + 44] != header:
        raise RuntimeError("GCBOOT header differs from the validated build")
    image[start:end] = data
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(image)
    result = {"source": str(source), "output": str(target),
              "changed_span": [record["data"], record["header"]],
              "old_data_sha256": OLD_DATA_SHA256,
              "new_data_sha256": manifest["data_sha256"],
              "scope": "disposable emulator fixture only; no hardware install"}
    (target.parent / "patch.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
