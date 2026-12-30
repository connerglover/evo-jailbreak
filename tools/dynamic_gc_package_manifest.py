"""Bind the emulator GCFIXC checkpoint to its package inputs and files.

The source digest deliberately excludes generated stage bytes: GCFIXC embeds
that digest, and the stage bytes embed GCFIXC. The separately indexed output
hashes cover exact transfer files without making that dependency circular.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT


SOURCE_PATHS = (
    "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2",
    "loader/template.py",
    "payload/archive_boot_record_seed.bin",
    "payload/archive_gc_stack_relocator.S",
    "payload/archive_gc_icon_provider.S",
    "payload/archive_gc_boot.S",
    "payload/archive_checkpoint_select.c.in",
    "payload/archive_checkpoint_append.c.in",
    "payload/archive_dynamic_gc_stage.c.in",
    "payload/archive_dynamic_gc_finalize.c.in",
    "payload/archive_dynamic_gc_reset.c.in",
    "payload/evo_program_runner.c",
    "payload/systick_home_tile.S",
    "payload/archive_gc_refresh_inline.inc",
    "sdk/evo_program.h",
    "tools/build_gc_boot_record.py",
    "tools/build_gc_smartpad_ram_image.py",
    "tools/build.py",
    "tools/build_segmented_app_installer.py",
    "tools/relocate_stock_smartpad.py",
    "tools/home_icon.py",
    "tools/build_checkpoint_append_probe.py",
    "tools/build_dynamic_gc_stage.py",
    "tools/build_dynamic_gc_finalize.py",
    "tools/build_dynamic_gc_reset.py",
    "tools/probe_deferred_ram_reset.py",
    "tools/probe_dynamic_gc_bootstrap.py",
    "tools/probe_dynamic_gc_one_run_reset.py",
    "tools/dynamic_gc_package_manifest.py",
    "tools/archive_python_record.py",
    "tools/archive_checkpoint_scan.py",
    "tools/probe_current_icon_gc.py",
    "tools/install_checkpoint.py",
)
STAGE_NAMES = tuple(f"DYSTG{at}" for at in range(24)) + (
    "DYRESET", "DYFIN", "DYCKP", "DYCTRL")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(data: dict) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True).encode("ascii")


def source_inputs(flash: bytes, *, allow_retired: bool = False) -> dict:
    matches = [entry for entry in entries(flash)
               if entry.name == "GCFIXB" and
               entry.status in ((0, 255) if allow_retired else (255,)) and
               entry.length == 4096]
    if len(matches) != 1:
        raise ValueError("package needs exactly one active 4096-byte GCFIXB")
    old = matches[0]
    old_record = bytearray(flash[16 + old.data:16 + old.header + 44])
    if len(old_record) != 4140:
        raise ValueError("old GCFIXB record is truncated")
    old_record[4096 + 4] = 255
    return {
        "format": "EVO-GCFIXC-emulator-package-v1",
        "checkpoint": {"name": "EVCKPA", "next_stage": 7, "sequence": 23},
        "old_record_sha256": sha(old_record),
        "stage_names": list(STAGE_NAMES),
        "sources": {name: sha((ROOT / name).read_bytes()) for name in SOURCE_PATHS},
        "target": {"name": "GCFIXC", "data_bytes": 6144,
                   "block_bytes": 256, "blocks": 24},
    }


def manifest_digest(flash: bytes) -> bytes:
    return hashlib.sha256(canonical(source_inputs(flash))).digest()


def write_index(output: Path, flash: bytes, modules: dict[str, Path]) -> dict:
    if set(modules) != set(STAGE_NAMES):
        raise ValueError("package must contain the complete 28-stage set")
    inputs = source_inputs(flash)
    artifacts = {name: sha(modules[name].read_bytes()) for name in STAGE_NAMES}
    index = {"inputs": inputs,
             "manifest_sha256": sha(canonical(inputs)),
             "artifacts_sha256": artifacts}
    output.write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    verify_index(output, flash, modules)
    return index


def verify_index(index_file: Path, flash: bytes,
                 modules: dict[str, Path] | None = None,
                 allow_retired: bool = False) -> dict:
    index = json.loads(index_file.read_text(encoding="utf-8"))
    inputs = source_inputs(flash, allow_retired=allow_retired)
    if (index.get("inputs") != inputs or
            index.get("manifest_sha256") != sha(canonical(inputs))):
        raise ValueError("package input manifest differs from current sources or old hook")
    artifacts = index.get("artifacts_sha256")
    if not isinstance(artifacts, dict) or set(artifacts) != set(STAGE_NAMES):
        raise ValueError("package artifact index is incomplete")
    if modules is not None:
        for name in STAGE_NAMES:
            if sha(modules[name].read_bytes()) != artifacts[name]:
                raise ValueError(f"package artifact {name} differs")
    return index
