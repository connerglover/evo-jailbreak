"""Build a distinct, strict-erased GD11 recovery writer for emulator review.

This builder only writes local .build artifacts. It never accesses USB.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from audit_launcher_registry import ROOT
from validate_archive_wrap import run
import run_resident_v7_usb as v7


SOURCE = ROOT / ".build/resident-v7-source-a/candidate/stage-11-data.S"
SOURCE_SHA = "eca22b25193e2e39852de489362efcb6dae4a611a721af9f1a2dcd22895fa671"
ORIGINAL_PROGRAM_SHA = "4880db21a8f53a1e42061ae0651be7af285348331dfa3b60131881289ddd329e"
TARGET = 0x00FBE3E8
SIZE = 256
ANCHOR = "    /* A completed stage is a no-op. Resume only after a whole-word prefix\n"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def build(output: Path) -> dict:
    if (not output.resolve().is_relative_to((ROOT / ".build").resolve())
            or output.exists()):
        raise RuntimeError("recovery writer needs a fresh disposable .build directory")
    metadata = v7.package()
    stage = metadata["by_index"][11]
    data = (v7.PACKAGE / "GCFIXD.data.bin").read_bytes()
    original = v7.PACKAGE / "stage-11-data.py"
    if (sha(SOURCE.read_bytes()) != SOURCE_SHA or
            sha(original.read_bytes()) != ORIGINAL_PROGRAM_SHA or
            stage["program_sha256"] != ORIGINAL_PROGRAM_SHA or
            stage["label"] != "data" or stage["bytes"] != SIZE or
            int(stage["target_vma"], 16) != TARGET or
            data[11 * SIZE:12 * SIZE] == bytes([255]) * SIZE or
            sha(data[11 * SIZE:12 * SIZE]) != stage["content_sha256"]):
        raise RuntimeError("pinned GD11 source, package, or target differs")
    source = SOURCE.read_text(encoding="utf-8")
    if source.count(ANCHOR) != 1 or source.count("    ldr r0,=0x00fbe3e8\n") != 2:
        raise RuntimeError("GD11 source insertion point changed")
    # The original writer accepts compatible partially programmed words and a
    # completed no-op. Recovery requires the full target erased at entry.
    guard = (
        "    /* Separate recovery stage: require all GD11 target bytes erased. */\n"
        f"    ldr r0,=0x{TARGET:08x}\n"
        f"    ldr r1,={SIZE // 4}\n"
        "    ldr r2,=0xffffffff\n"
        "recovery_target_erased:\n"
        "    ldr r3,[r0],#4\n"
        "    cmp r3,r2\n"
        "    bne occupied\n"
        "    subs r1,#1\n"
        "    bne recovery_target_erased\n"
    )
    modified = source.replace(ANCHOR, guard + ANCHOR)
    output.mkdir(parents=True)
    assembly = output / "GDR11.S"
    program = output / "GDR11.py"
    assembly.write_text(modified, encoding="utf-8")
    run(output / "GDR11-build.txt", "python", str(ROOT / "tools/build.py"),
        str(assembly), "--output", str(program))
    if sha(program.read_bytes()) == ORIGINAL_PROGRAM_SHA:
        raise RuntimeError("recovery writer is identical to original GD11 writer")
    result = {"stage": 11, "scope": "offline recovery candidate; hardware disabled",
              "target_vma": f"0x{TARGET:08x}", "target_bytes": SIZE,
              "target_sha256": stage["content_sha256"],
              "erased_target_check": "exact comparison of 64 four-byte words",
              "original_program_sha256": ORIGINAL_PROGRAM_SHA,
              "source_sha256": sha(assembly.read_bytes()),
              "program": str(program), "program_sha256": sha(program.read_bytes()),
              "additional_guard": "all 256 target bytes must be erased at entry"}
    (output / "manifest.json").write_text(json.dumps(result, indent=2) + "\n",
                                                encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.output), indent=2))
