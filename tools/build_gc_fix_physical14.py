"""Build the GCFIXA replacement for the scanned physical 14-record order.

The lower 500-byte AppVar remains in place. Its data are intentionally not
assumed to match the emulator export; only its header is a layout guard.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from audit_launcher_registry import ROOT
from build_gc_fix14 import Layout, build


PHYSICAL_LAYOUT = Layout(
    free_header=0x00FC08E8,
    old_header=0x00FC1B34,
    old_record_fnv=0xBC55A030,
    required_headers=(
        (0x00FC41B8, 0x751E1795),  # APPIMG
        (0x00FC3B8C, 0xA71AE4EA),  # EVCAPP
        (0x00FC2B60, 0x1C2BB585),  # ICOAPP
        (0x00FC1B34, 0x666D743F),  # active GCBOOT
    ),
    lower_header=0x00FC0B08,
)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_flash", type=Path)
    parser.add_argument("--output-dir", type=Path,
                        default=ROOT / ".build/gc-fix14-physical-candidate")
    args = parser.parse_args()
    print(json.dumps(build(args.source_flash, args.output_dir, PHYSICAL_LAYOUT),
                     indent=2))
