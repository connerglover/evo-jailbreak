"""Build four archived, letter-named GCFIXC data modules for emulator trial."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload
from build_checkpoint_append_probe import FIXTURE_MANIFEST
from build_gc_boot_record import build as build_record
from build_segmented_app_installer import fnv1a
from build_dynamic_gc_stage import name_words


def build(source_flash: bytes, output: Path,
          retired_4k_fnv: int | None = None,
          old_name: str = "GCFIXB",
          legacy_runner: bool = False) -> dict:
    if old_name not in ("GCFIXB", "GCFIXD", "GCFIXE"):
        raise ValueError("unsupported resident hook name")
    hook = [e for e in entries(source_flash)
            if e.name == old_name and e.status == 255 and e.length == 12288]
    if len(hook) != 1:
        raise RuntimeError(f"source lacks unique resident {old_name}")
    prefix = fnv1a(source_flash[16 + hook[0].data:16 + hook[0].data + 8192])
    output.mkdir(parents=True, exist_ok=True)
    legacy_image = None
    if legacy_runner:
        legacy_image = (ROOT / "payload/evo_program_runner_legacy.bin").read_bytes()
        if hashlib.sha256(legacy_image).hexdigest() != \
                "7822cca6ab53f681ca0c3fb57554c1e5e60a780949bd105c461df80b9b7370bf":
            raise RuntimeError("legacy EVOP runner image changed")
    record, header, _ = build_record(output / "record", runner=True, restore_15=True,
                                 checkpoint_manifest=FIXTURE_MANIFEST,
                                 runner_image=legacy_image,
                                 stub_gcfixc=True,
                                 retire_gcfixb_prefix_fnv=(prefix if old_name == "GCFIXB" else None),
                                 retire_gcfixd_prefix_fnv=(prefix if old_name == "GCFIXD" else None),
                                 retire_gcfixe_prefix_fnv=(prefix if old_name == "GCFIXE" else None))
    data = bytearray(record)
    data[20:28] = b"GCFIXC\0\0"
    header = bytearray(header)
    struct.pack_into("<8H", header, 28,
                     *(0xE800 + ord(ch) - ord("A") for ch in "GCFIXC"), 0, 0)
    if len(data) != 6144:
        raise RuntimeError("GCFIXC data length changed")
    data = bytes(data)
    template = (ROOT / "payload/archive_grouped_data_stage.c.in").read_text(encoding="utf-8")
    modules = []
    for index in range(4):
        name = f"EVS{chr(ord('A') + index)}"
        block = data[index * 1536:(index + 1) * 1536]
        values = struct.unpack("<384I", block)
        replacements = {
            "@GROUP_INDEX@": str(index),
            "@OLD_PREFIX_FNV@": f"0x{prefix:08x}",
            "@OLD_THIRD_WORD@": f"0x{name_words(old_name)[2]:08x}",
            "@RETIRED_4K_FNV@": f"0x{retired_4k_fnv or 0:08x}",
            "@PRIOR_FNV@": f"0x{fnv1a(data[:index * 1536]):08x}",
            "@DATA_ASSIGNMENTS@": "\n".join(
                f"    wanted[{j}] = 0x{value:08x}u;"
                for j, value in enumerate(values)),
        }
        source = template
        for key, value in replacements.items():
            if source.count(key) != 1:
                raise RuntimeError(f"group template placeholder {key} changed")
            source = source.replace(key, value)
        c_path = output / f"{name}.c"
        c_path.write_text(source, encoding="utf-8")
        native, _ = compile_payload(
            c_path, output / f"native-{name}",
            ("EVO_ALLOW_RETIRED_GCFIXB4=1",) if retired_4k_fnv is not None
            else ())
        py_source = (b"# Emulator-only grouped stage.\r\nPAYLOAD = " +
                     bytes_literal(native).encode("ascii") + b"\r\n")
        py_path = output / f"{name}.py"
        py_path.write_bytes(py_source)
        modules.append({"name": name, "file": str(py_path),
                        "program_sha256": hashlib.sha256(py_source).hexdigest(),
                        "record_length": 25 + len(name) + len(py_source) + 1,
                        "payload_bytes": len(native),
                        "payload_fnv": f"0x{fnv1a(native):08x}"})
    result = {"output": str(output), "old_prefix_fnv": f"0x{prefix:08x}",
              "old_name": old_name,
              "retired_4k_fnv": (f"0x{retired_4k_fnv:08x}"
                                  if retired_4k_fnv is not None else None),
              "new_data_fnv": f"0x{fnv1a(data):08x}",
              "new_data_sha256": hashlib.sha256(data).hexdigest(),
              "modules": modules, "scope": "emulator bundle; no hardware install"}
    (output / "GCFIXC.data.bin").write_bytes(data)
    (output / "GCFIXC.header.bin").write_bytes(header)
    (output / "manifest.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    return result


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("source_flash", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.source_flash.read_bytes(), args.output_dir), indent=2))
