"""Patch a disposable resident fixture with the current EVOP runner for testing."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build import compile_payload


SOURCE = ROOT / ".build/guest-resident-upgrade-lipt786_/working.flash"
RUNNER_OFFSET = 3072
RUNNER_SLOT = 752
COPY_COUNT_OFFSET = 112 + 0x16c
OLD_SLOT_SHA256 = "60a17d81cbeb74493ae0417f5e76295a45edca1c1bc832aae56ea04818df82a0"


def relocate_data(data: bytearray, build_dir: Path) -> dict:
    if len(data) != 12288:
        raise RuntimeError("resident record must be 12 KiB")
    if hashlib.sha256(data[RUNNER_OFFSET:RUNNER_OFFSET + RUNNER_SLOT]).hexdigest() != \
            OLD_SLOT_SHA256 or data[COPY_COUNT_OFFSET:COPY_COUNT_OFFSET + 4] != \
            bytes.fromhex("4ff0a202"):
        raise RuntimeError("resident runner slot or copy instruction differs")
    runner, _ = compile_payload(ROOT / "payload/evo_program_runner.c", build_dir)
    if len(runner) > RUNNER_SLOT or len(runner) & 3 or len(runner) // 4 > 255:
        raise RuntimeError("current EVOP runner exceeds its resident slot")
    data[COPY_COUNT_OFFSET:COPY_COUNT_OFFSET + 4] = \
        bytes((0x4f, 0xf0, len(runner) // 4, 0x02))
    data[RUNNER_OFFSET:RUNNER_OFFSET + RUNNER_SLOT] = \
        runner + b"\xff" * (RUNNER_SLOT - len(runner))
    return {"runner_bytes": len(runner), "exec_ram": "0x20173000",
            "previous_slot_sha256": OLD_SLOT_SHA256}


def patch(source: Path, output: Path) -> dict:
    image = bytearray(source.read_bytes())
    matches = [entry for entry in entries(image)
               if entry.name == "GCFIXD" and entry.status == 255
               and entry.length == 12288]
    if len(matches) != 1:
        raise RuntimeError("fixture lacks one active 12 KiB GCFIXD")
    start = 16 + matches[0].data
    data = bytearray(image[start:start + 12288])
    info = relocate_data(data, output.parent / "relocated-runner-build")
    image[start:start + 12288] = data
    output.write_bytes(image)
    return {"flash": str(output), "runner_bytes": info["runner_bytes"],
            "runner_data_vma": f"0x{matches[0].data + RUNNER_OFFSET:08x}",
            "scope": "host-patched disposable emulator fixture only"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(patch(SOURCE, args.output.resolve()))
