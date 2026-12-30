"""Measure whether the current 4 KiB hook can contain a GD00 native decoder.

The decoder is source-built for a minimal rewrapped GD00 Archive module. This
is an offline capacity control, not a flash patch or hardware installer.
"""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
import struct
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build import compile_payload
from build_segmented_app_installer import fnv1a
from probe_first_tile_stage import words


SOURCE = ROOT / ".build/resident-gc-final-gc-8sz93dfm/working.flash"
SOURCE_SHA = "1e176a068dbcacd6e1b1117587823f5301b70b671ae38123df328cdac7c6c7eb"
STAGE = ROOT / ".build/resident-v7-source-a/candidate/stage-00-data.py"
STAGE_SHA = "72d9122aea12b782f91d48b0962650aad35b2578513cc4f55c7594ef5a0faf38"
GD00_TARGET = 0x00FBD8E8


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def native_payload(program: Path) -> bytes:
    tree = ast.parse(program.read_text(encoding="utf-8"))
    matches = [ast.literal_eval(node.value.args[0]) for node in ast.walk(tree)
               if (isinstance(node, ast.Assign) and
                   any(isinstance(item, ast.Name) and item.id == "payload"
                       for item in node.targets) and
                   isinstance(node.value, ast.Call) and
                   isinstance(node.value.func, ast.Name) and
                   node.value.func.id == "bytearray" and len(node.value.args) == 1)]
    if len(matches) != 1 or not isinstance(matches[0], bytes):
        raise RuntimeError("GD00 native payload extraction changed")
    return matches[0]


def main() -> None:
    image, script = SOURCE.read_bytes(), STAGE.read_bytes()
    if digest(image) != SOURCE_SHA or digest(script) != STAGE_SHA:
        raise RuntimeError("pinned source or GD00 script changed")
    hooks = [item for item in entries(image)
             if item.name == "GCFIXB" and item.status == 255]
    if len(hooks) != 1 or hooks[0].length != 4096:
        raise RuntimeError("source lacks the unique active 4 KiB hook")
    hook = image[16 + hooks[0].data:16 + hooks[0].header]
    if (digest(hook) != "d559e2aee81a76f1b9f366069f1f8d65aacf7e9ee5dd962de4ba2a12b336b773" or
            image[16 + GD00_TARGET:16 + GD00_TARGET + 256] != b"\xff" * 256):
        raise RuntimeError("current hook or pinned GD00 target changed")
    runs = []
    start = None
    for offset, value in enumerate(hook + b"\x00"):
        if value == 255 and start is None:
            start = offset
        elif value != 255 and start is not None:
            runs.append((start, offset - start))
            start = None
    payload = native_payload(STAGE)
    name = "GD00"
    ascii_words = struct.unpack("<2I", name.encode().ljust(8, b"\0"))
    keys = ("WORD0", "WORD1", "WORD2", "WORD3", "ASCII_WORD0", "ASCII_WORD1",
            "NAME_LENGTH", "RECORD_LENGTH", "PAYLOAD_LENGTH", "PAYLOAD_FNV")
    values = (*words(name), *ascii_words, len(name), 1500, len(payload), fnv1a(payload))
    defines = tuple(f"EVO_STAGE_{key}=0x{value:x}u"
                    for key, value in zip(keys, values))
    output = Path(tempfile.mkdtemp(prefix="inplace-gd00-capacity-", dir=ROOT / ".build"))
    candidate, _ = compile_payload(ROOT / "payload/archive_stage_decode_probe.c",
                                   output / "decoder", defines + ("EVO_STAGE_EXECUTE=1",))
    if len(payload) != 640 or len(candidate) != 660:
        raise RuntimeError("source-built GD00 decoder changed size")
    erased_total = hook.count(255)
    largest_run = max(length for _, length in runs)
    compatible_offsets = [offset for offset in range(0, len(hook) - len(candidate) + 1, 2)
                          if all((prior & wanted) == wanted
                                 for prior, wanted in zip(
                                     hook[offset:offset + len(candidate)], candidate))]
    if (erased_total != 361 or largest_run != 104 or
            len(candidate) <= erased_total or compatible_offsets):
        raise RuntimeError("4 KiB in-place capacity conclusion changed")
    result = {"source_flash_sha256": SOURCE_SHA, "hook_data_vma": f"0x{hooks[0].data:08x}",
              "hook_data_sha256": digest(hook), "erased_bytes_total": erased_total,
              "largest_contiguous_erased_run": largest_run,
              "GD00_native_payload_bytes": len(payload),
              "source_built_decoder_bytes": len(candidate),
              "flash_bit_compatible_halfword_aligned_placements": len(compatible_offsets),
              "GD00_target_still_erased": True,
              "existing_decoder_fits_in_place": False,
              "scope": "offline source-built decoder capacity; does not rule out a different compact design",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
