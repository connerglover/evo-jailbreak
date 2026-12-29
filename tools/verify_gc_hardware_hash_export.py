"""Compare the current physical EVHAA export with the saved 16-record baseline."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from audit_launcher_registry import ROOT
from decode_archive_data_hashes import decode


BASELINE = ROOT / ".build/hardware-archive-export-2026-12-28/icon-upgrade-data-verification.json"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("list_file", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    current = decode(args.list_file.resolve(), 16, 0xEAE2DCC1)
    previous = json.loads(BASELINE.read_text(encoding="utf-8"))
    expected = [record["payload_fnv1a32"] for record in previous["records"]]
    if (current["next_header_vma"] != "0x00fc1290" or
            current["record_payload_fnv1a32"] != expected):
        raise RuntimeError("current Archive payload hashes differ from the saved hardware baseline")
    result = {"current_export": current["source"],
              "record_count": 16, "next_header_vma": current["next_header_vma"],
              "list_fnv1a32": current["list_fnv1a32"],
              "all_sixteen_payload_hashes_match_prior_hardware": True,
              "scope": "owner-exported read-only calculator hash list; no flash write"}
    encoded = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded, encoding="utf-8")
    print(encoded)


if __name__ == "__main__":
    main()
