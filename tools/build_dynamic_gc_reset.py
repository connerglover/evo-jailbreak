"""Build emulator-only Archive-guarded GCFIXC deferred Reset RAM module."""

from __future__ import annotations

import hashlib
from pathlib import Path

from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload
from build_dynamic_gc_stage import name_words
from build_segmented_app_installer import fnv1a
from install_checkpoint import record as checkpoint_record


def build(output: Path, *, checkpoint_manifest: bytes,
          old_retired_fnv: int, new_record_fnv: int,
          module_only: bool = True, no_reset: bool = False) -> dict:
    if len(checkpoint_manifest) != 32:
        raise ValueError("checkpoint manifest must be a SHA-256 digest")
    if not 0 <= old_retired_fnv <= 0xffffffff or \
            not 0 <= new_record_fnv <= 0xffffffff:
        raise ValueError("record FNV values must fit uint32")
    ck_data, ck_header = checkpoint_record("EVCKPA", checkpoint_manifest, 7, 23)
    values = {
        "@CHECKPOINT_FNV@": f"0x{fnv1a(ck_data + ck_header):08x}",
        "@OLD_RETIRED_FNV@": f"0x{old_retired_fnv:08x}",
        "@NEW_RECORD_FNV@": f"0x{new_record_fnv:08x}",
    }
    for prefix, name in (("OLD", "GCFIXB"), ("CHECK", "EVCKPA"),
                         ("NEW", "GCFIXC")):
        for index, value in enumerate(name_words(name)):
            values[f"@{prefix}_WORD{index}@"] = f"0x{value:08x}"
    source = (ROOT / "payload/archive_dynamic_gc_reset.c.in").read_text(
        encoding="utf-8")
    for placeholder, value in values.items():
        if source.count(placeholder) != 1:
            raise RuntimeError(f"missing or repeated {placeholder}")
        source = source.replace(placeholder, value)
    output.parent.mkdir(parents=True, exist_ok=True)
    c_file = output.with_suffix(".c")
    c_file.write_text(source, encoding="utf-8")
    payload, _ = compile_payload(c_file, output.parent / f"native-{output.stem}",
                                 ("EVO_NO_RESET=1",) if no_reset else ())
    loader = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    output.write_text(
        "# Emulator-only guarded deferred Reset RAM; never use on hardware.\n" +
        ("PAYLOAD = " + bytes_literal(payload) + "\n" if module_only else
         loader.replace("__PAYLOAD_BYTES__", bytes_literal(payload))),
        encoding="utf-8")
    return {"module_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "payload_bytes": len(payload), "checkpoint_fnv": values["@CHECKPOINT_FNV@"],
            "old_retired_fnv": values["@OLD_RETIRED_FNV@"],
            "new_record_fnv": values["@NEW_RECORD_FNV@"],
            "no_reset": no_reset}
