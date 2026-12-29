"""Patch a disposable emulator GCFIXA data record with Home count-15 repair.

This is a host-created research fixture, not an Archive installation path and
never a program to transfer to hardware.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT
from build_gc_boot_record import build as build_record
from probe_current_icon_gc import records


SOURCE = ROOT / ".build/gc-fix14-q4ma8xm4/working.flash"


def main() -> None:
    output = Path(tempfile.mkdtemp(prefix="home-restore15-", dir=ROOT / ".build"))
    baseline, _, baseline_manifest = build_record(output / "baseline-build", runner=True)
    repaired, _, repaired_manifest = build_record(output / "repaired-build",
                                                  runner=True, restore_15=True)
    baseline = bytearray(baseline)
    repaired = bytearray(repaired)
    baseline[20:28] = b"GCFIXA\0\0"
    repaired[20:28] = b"GCFIXA\0\0"
    flash = bytearray(SOURCE.read_bytes())
    item = records(flash)["GCFIXA"]
    if item["length"] != 4096 or item["status"] != 255:
        raise RuntimeError("fixture lacks active GCFIXA")
    start = 16 + item["data"]
    if flash[start:start + 4096] != baseline:
        raise RuntimeError("source GCFIXA differs from baseline builder")
    changed = [index for index, (a, b) in enumerate(zip(baseline, repaired))
               if a != b]
    if not changed or min(changed) < 112 or max(changed) >= 1536:
        raise RuntimeError("repair changed unexpected GCFIXA data positions")
    original = bytes(flash)
    flash[start:start + 4096] = repaired
    target = output / "patched.flash"
    target.write_bytes(flash)
    if (flash[16 + 0x380000:start] != original[16 + 0x380000:start] or
            flash[start + 4096:16 + 0x1000000] !=
            original[start + 4096:16 + 0x1000000]):
        raise RuntimeError("fixture patch changed other Archive or signed images")
    result = {"patched_flash": str(target), "record_address": item["header"],
              "changed_data_bytes": len(changed),
              "baseline_tick_bytes": baseline_manifest["tick_bytes"],
              "repaired_tick_bytes": repaired_manifest["tick_bytes"],
              "repaired_provider_offset": repaired_manifest["provider_offset"],
              "baseline_data_sha256": hashlib.sha256(baseline).hexdigest(),
              "repaired_data_sha256": hashlib.sha256(repaired).hexdigest(),
              "scope": "synthetic host patch on disposable emulator flash; not hardware"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
