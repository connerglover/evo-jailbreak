"""Build an emulator-only, layout-relative GCFIXC commit payload."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct

from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload
from build_checkpoint_append_probe import FIXTURE_MANIFEST
from build_dynamic_gc_stage import name_words
from build_gc_boot_record import build as build_record
from build_segmented_app_installer import fnv1a
from install_checkpoint import record as checkpoint_record
from probe_current_icon_gc import records


OLD_SOURCE = ROOT / ".build/checkpoint-gcfixb-cbohux91/working.flash"


def build(output: Path, *, module_only: bool = False,
          stop_after: str | None = None,
          distinguish_complete: bool = False,
          checkpoint_manifest: bytes = FIXTURE_MANIFEST) -> dict:
    if stop_after not in (None, "retire", "tail"):
        raise ValueError("stop_after must be retire, tail, or None")
    output.parent.mkdir(parents=True, exist_ok=True)
    data, header, _ = build_record(output.parent / "record", runner=True,
                                   restore_15=True,
                                   checkpoint_manifest=checkpoint_manifest)
    data, header = bytearray(data), bytearray(header)
    data[20:28] = b"GCFIXC\0\0"
    struct.pack_into("<8H", header, 28,
                     *(0xE800 + ord(ch) - ord("A") for ch in "GCFIXC"), 0, 0)
    prior = OLD_SOURCE.read_bytes()
    old = records(prior)["GCFIXB"]
    old_bytes = bytearray(prior[16 + old["data"]:16 + old["header"] + 44])
    if len(old_bytes) != 4140 or fnv1a(old_bytes) != 0x3B3F6DA3:
        raise RuntimeError("old record fixture changed")
    old_bytes[4096 + 4] = 0
    replacements = {
        "@DATA_FNV@": f"0x{fnv1a(data):08x}",
        "@CHECKPOINT_FNV@": f"0x{fnv1a(b''.join(checkpoint_record('EVCKPA', checkpoint_manifest, 7, 23))):08x}",
        "@OLD_RETIRED_FNV@": f"0x{fnv1a(old_bytes):08x}",
        "@HEADER_ASSIGNMENTS@": "\n".join(
            f"    wanted[{at}] = 0x{value:08x}u;"
            for at, value in enumerate(struct.unpack("<11I", header))),
    }
    for prefix, name in (("OLD", "GCFIXB"), ("CHECK", "EVCKPA"),
                         ("NEW", "GCFIXC")):
        for at, value in enumerate(name_words(name)):
            replacements[f"@{prefix}_WORD{at}@"] = f"0x{value:08x}"
    source = (ROOT / "payload/archive_dynamic_gc_finalize.c.in").read_text(
        encoding="utf-8")
    for placeholder, value in replacements.items():
        if source.count(placeholder) != 1:
            raise RuntimeError(f"missing or repeated {placeholder}")
        source = source.replace(placeholder, value)
    c_file = output.with_suffix(".c")
    c_file.write_text(source, encoding="utf-8")
    defines = (("EVO_STOP_AFTER_RETIRE=1",) if stop_after == "retire" else
               ("EVO_STOP_AFTER_TAIL=1",) if stop_after == "tail" else ()) + \
              (("EVO_DISTINGUISH_COMPLETE=1",) if distinguish_complete else ())
    payload, _ = compile_payload(c_file, output.parent / f"native-{output.stem}",
                                 defines)
    loader = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    output.write_text(
        "# Emulator-only GCFIXC commit; never use on hardware.\n" +
        ("PAYLOAD = " + bytes_literal(payload) + "\n" if module_only else
         loader.replace("__PAYLOAD_BYTES__", bytes_literal(payload))),
        encoding="utf-8")
    return {"payload_bytes": len(payload), "program_bytes": output.stat().st_size,
            "program_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "data_fnv": f"0x{fnv1a(data):08x}",
            "record_fnv": f"0x{fnv1a(data + header):08x}",
            "old_retired_fnv": f"0x{fnv1a(old_bytes):08x}",
            "module_only": module_only, "stop_after": stop_after,
            "distinguish_complete": distinguish_complete,
            "output": str(output)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--module-only", action="store_true")
    parser.add_argument("--stop-after", choices=("retire", "tail"))
    parser.add_argument("--distinguish-complete", action="store_true")
    args = parser.parse_args()
    print(json.dumps(build(args.output.resolve(), module_only=args.module_only,
                           stop_after=args.stop_after,
                           distinguish_complete=args.distinguish_complete), indent=2))
