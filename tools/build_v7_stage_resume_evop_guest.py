"""Build a manifest-bound, single GD data-stage EVOP guest carrier.

This builder is for disposable emulator flash only. It neither opens USB nor
produces a calculator installer package.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build_evo_program import build as build_evop, parse_transfer_source
from build_segmented_app_installer import fnv1a
from build_dynamic_gc_stage import name_words
from install_checkpoint import record, source as checkpoint_source
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from archive_python_record import encode as encode_python_record


STAGE_SOURCE_SHA256 = "752b7af2d02d7df4ba60b04070634c92f6da36ec543b14cc8cff65e143e8e3ec"
STAGE_FIRST_SHA256 = "9f92bc367c5637f4f65ac2051eff1ee77750d241dc0a3c555ab70d0d7a88cdec"
CHECKPOINT_NAME = "EVCKPB"
CHECKPOINT_STAGE = 0
CHECKPOINT_SEQUENCE = 25
HOOK_DATA_SHA256 = "b1c291f61eaa1a5404fe0291f8d0e1cbb8639a94713222774431189b0b08f4c1"
HOOK_PACKAGE = ROOT / ".build/v7-auto-evop-stage-resume-2520-a"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build(output: Path, *, hook_data: bytes | None = None) -> dict:
    if output.exists():
        raise RuntimeError("use a fresh disposable output directory")
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("pinned source fixture differs")
    old = [item for item in entries(source)
           if item.status == 255 and item.name == "GCFIXD"]
    if len(old) != 1 or old[0].length != 12288:
        raise RuntimeError("one active pinned GCFIXD target is required")
    target = source[16 + old[0].data:16 + old[0].header]
    if sha(target) != STAGE_SOURCE_SHA256 or sha(target[:256]) != STAGE_FIRST_SHA256:
        raise RuntimeError("pinned GD00 stage content differs")
    if hook_data is None:
        hook_data = (HOOK_PACKAGE / "GCFIXC.data.bin").read_bytes()
        if len(hook_data) != 7168 or sha(hook_data) != HOOK_DATA_SHA256:
            raise RuntimeError("source-built auto-EVOP hook differs")
    elif len(hook_data) < 7168 or len(hook_data) > 16384 or len(hook_data) % 4:
        raise RuntimeError("guest hook length is outside the bounded record")
    manifest = hashlib.sha256(target).digest()
    data, header = record(CHECKPOINT_NAME, manifest,
                          CHECKPOINT_STAGE, CHECKPOINT_SEQUENCE)
    if len(data) != 124 or len(header) != 44:
        raise RuntimeError("checkpoint record shape differs")
    output.mkdir(parents=True)
    script = checkpoint_source(manifest, CHECKPOINT_STAGE,
                               CHECKPOINT_SEQUENCE).replace(b"\n", b"\r\n")
    (output / f"{CHECKPOINT_NAME}.py").write_bytes(script)
    words = struct.unpack("<64I", target[:256])
    check_words = name_words(CHECKPOINT_NAME)
    replacements = {
        "@CHECKPOINT_LABEL@": CHECKPOINT_NAME,
        "@CHECKPOINT_FNV@": f"0x{fnv1a(data + header):08x}",
        "@HOOK_FNV@": f"0x{fnv1a(hook_data):08x}",
        "@HOOK_LENGTH@": str(len(hook_data)),
        "@CHECK_WORD0@": f"0x{check_words[0]:08x}",
        "@CHECK_WORD1@": f"0x{check_words[1]:08x}",
        "@CHECK_WORD2@": f"0x{check_words[2]:08x}",
        "@STAGE_WORDS@": ",\n".join(
            "    " + ", ".join(f"0x{part:08x}u" for part in words[at:at + 4])
            for at in range(0, 64, 4)),
    }
    template = (ROOT / "payload/reset_prompt_stage_resume_evop_guest.c.in").read_text()
    for needle, replacement in replacements.items():
        if template.count(needle) != 1:
            raise RuntimeError(f"missing or repeated stage source token {needle}")
        template = template.replace(needle, replacement)
    compiled_source = output / "EVCOMP.c"
    compiled_source.write_text(template, encoding="utf-8")
    result = build_evop(compiled_source, output / "EVCOMP.evop",
                        output / "EVCOMP.py", linked=True)
    transfer = (output / "EVCOMP.py").read_text(encoding="utf-8")
    container = (output / "EVCOMP.evop").read_bytes()
    record_data = None
    for padding in range(4):
        candidate = transfer + "#\n" * padding
        if parse_transfer_source(candidate) != container:
            raise RuntimeError("EVCOMP carrier did not round trip")
        try:
            record_data, _ = encode_python_record("EVCOMP", candidate.encode("ascii"))
        except RuntimeError:
            continue
        transfer = candidate
        (output / "EVCOMP.py").write_text(transfer, encoding="ascii")
        break
    if record_data is None:
        raise RuntimeError("EVCOMP source did not fit an aligned Archive record")
    result.update({"scope": "emulator only, no USB or calculator",
                   "gd_stage": 0, "target_record": "future GCFIXF",
                   "stage_sha256": STAGE_FIRST_SHA256,
                   "manifest_sha256": manifest.hex(),
                   "checkpoint_record_fnv": f"0x{fnv1a(data + header):08x}",
                   "checkpoint_data_sha256": sha(data),
                   "carrier_archive_length": len(record_data),
                   "hook_data_sha256": sha(hook_data)})
    (output / "manifest.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.output), indent=2))
