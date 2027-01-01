"""Compile-only capacity probe for the pre-GC first-Home raw controller.

This models an Archive chain but writes no flash and executes no guest code.
It measures the callback slot before attempting a large host-seeded fixture.
"""

from __future__ import annotations

import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build import compile_payload
from build_combined_checkpoint_journal import _build_record
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from validate_combined_hook_install_guest import sha
from validate_combined_journal_archive_guest import os_record
from validate_first_home_raw_three_guest import (
    CALLBACK_AT, E_BYTES, controller_source, manifest_record, names_for,
)
from validate_raw_combined_three_stage_guest import carrier


def main() -> None:
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("pinned OS 7.1 source differs")
    output = Path(tempfile.mkdtemp(prefix="first-home-raw-capacity-", dir=ROOT / ".build"))
    rows = []
    for stages in (3, 4, 8, 16, 26, 41):
        free = entries(source)[-1].data - 44 - E_BYTES
        manifest, header, offsets = manifest_record(stages=stages)
        manifest_data = free - len(manifest)
        free = manifest_data - 44
        records, carrier_offsets = [], []
        for name in names_for(stages):
            data, head, offset = carrier(name, b"\xff" * 3000)
            address = free - len(data)
            records.append((address, data + head))
            carrier_offsets.append(offset)
            free = address - 44
        blank, model_header = _build_record(b"\xff" * 32, 43)
        wrapped, _ = os_record(blank, model_header)
        journal_data = free - len(wrapped)
        code = controller_source(records, carrier_offsets, journal_data,
                                 manifest_data, offsets)
        c_file = output / f"controller-{stages}.c"
        c_file.write_text(code, encoding="ascii")
        payload, _ = compile_payload(c_file, output / f"build-{stages}")
        rows.append({"stages": stages, "manifest_bytes": len(manifest),
                     "carrier_names_unique": len(set(names_for(stages))) == stages,
                     "controller_bytes": len(payload),
                     "fits_legacy_28000_slot": len(payload) <= E_BYTES - CALLBACK_AT,
                     "fits_24000_slot": len(payload) <= E_BYTES - 24000,
                     "free_after_journal": f"0x{journal_data - 44:08x}"})
    result = {"scope": "compile-only 3..41 carrier capacity; no guest or hardware",
              "legacy_28000_slot_bytes": E_BYTES - CALLBACK_AT,
              "earlier_24000_slot_bytes": E_BYTES - 24000,
              "cases": rows, "output": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
