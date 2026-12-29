"""Build a guarded GCFIXB replacement for the physical-order GCFIXA layout.

The generated seven stages are an emulator candidate. Physical preflight,
interruption trials, and owner approval are required before device use.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from audit_launcher_registry import ROOT
from build_gc_fix14 import Layout, build


PHYSICAL_ORDER = Layout(
    free_header=0x00FBF8BC,
    old_header=0x00FC08E8,
    old_record_fnv=0x13123DB4,
    required_headers=(
        (0x00FC41B8, 0x751E1795),  # APPIMG
        (0x00FC3B8C, 0xA71AE4EA),  # EVCAPP
        (0x00FC2B60, 0x1C2BB585),  # ICOAPP
        (0x00FC1B34, 0xD1585BC0),  # retired GCBOOT
        (0x00FC08E8, 0x80B624FF),  # active GCFIXA
    ),
    old_name="GCFIXA",
    old_data_sha256="b9b3fef7ea4e76b8f811b576fcb166c5cdb2edb2fd6aab61ec91f4f9e3d4d1fa",
    new_name="GCFIXB",
    restore_15=True,
)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_flash", type=Path)
    parser.add_argument("--output-dir", type=Path,
                        default=ROOT / ".build/gc-home-fix15-build")
    args = parser.parse_args()
    print(json.dumps(build(args.source_flash, args.output_dir, PHYSICAL_ORDER),
                     indent=2))
