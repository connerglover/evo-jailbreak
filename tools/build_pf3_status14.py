"""Build a compact read-only check of the fourth physical GCFIXA data block."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from audit_launcher_registry import ROOT
from build_pf0_status14 import build


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "deliver/Pf3Status14.py")
    args = parser.parse_args()
    print(json.dumps(build(args.output.resolve(), index=3, label="PFTHREE"),
                     indent=2))
