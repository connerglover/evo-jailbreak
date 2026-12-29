"""Build read-only GCFIXA postflight for the scanned physical GCBOOT address."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from audit_launcher_registry import ROOT
from build_gc_fix_postflight14 import build


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "deliver/GcFixPhysicalPostflight14.py")
    args = parser.parse_args()
    print(json.dumps(build(args.output.resolve(), 0x00FC1B34), indent=2))
