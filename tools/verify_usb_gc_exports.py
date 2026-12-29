"""Compare pre/post-GarbageCollect USB exports byte for byte."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def files(folder: Path) -> dict[str, tuple[int, str]]:
    result = {}
    for path in folder.iterdir():
        if path.is_file() and path.name != "sha256.json":
            contents = path.read_bytes()
            result[path.name] = (len(contents), hashlib.sha256(contents).hexdigest())
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    before, after = files(args.before), files(args.after)
    if not before or before.keys() != after.keys():
        raise RuntimeError("export names are missing or differ")
    differences = [name for name in sorted(before) if before[name] != after[name]]
    report = {"files": len(before),
              "bytes": sum(size for size, _ in before.values()),
              "matching_files": len(before) - len(differences),
              "differences": differences,
              "scope": "USB-exported variable wrappers, not hidden Archive records"}
    print(json.dumps(report, indent=2))
    if differences:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
