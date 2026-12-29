"""Build a layout-relative, idempotent DYSTG0 retirement program."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload
from build_segmented_app_installer import fnv1a
from probe_first_tile_stage import words


def build(source_flash: bytes, output: Path) -> dict:
    old = [e for e in entries(source_flash)
           if e.name == "DYSTG0" and e.status == 255]
    if len(old) != 1 or old[0].type_id != 17:
        raise RuntimeError("source lacks one active DYSTG0 Python module")
    entry = old[0]
    data = source_flash[16 + entry.data:16 + entry.header + 44]
    retired = bytearray(data)
    retired[entry.length + 4] = 0
    fields = {"@OLD_LENGTH@": str(entry.length),
              "@OLD_ACTIVE_FNV@": f"0x{fnv1a(data):08x}",
              "@OLD_RETIRED_FNV@": f"0x{fnv1a(retired):08x}"}
    fields.update({f"@WORD{index}@": f"0x{value:08x}"
                   for index, value in enumerate(words(entry.name))})
    source = (ROOT / "payload/archive_retire_stage_module.c.in").read_text(encoding="utf-8")
    for key, value in fields.items():
        if source.count(key) != 1:
            raise RuntimeError(f"retirement template placeholder {key} changed")
        source = source.replace(key, value)
    output.parent.mkdir(parents=True, exist_ok=True)
    c_path = output.with_suffix(".c")
    c_path.write_text(source, encoding="utf-8")
    payload, _ = compile_payload(c_path, output.parent / f"native-{output.stem}")
    loader = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    output.write_text(loader.replace("__PAYLOAD_BYTES__", bytes_literal(payload)),
                      encoding="utf-8")
    return {"program": str(output), "program_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "payload_bytes": len(payload), "old_record_length": entry.length,
            "old_active_fnv": fields["@OLD_ACTIVE_FNV@"],
            "old_retired_fnv": fields["@OLD_RETIRED_FNV@"]}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("source_flash", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.source_flash.read_bytes(), args.output), indent=2))
