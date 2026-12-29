"""Patch a disposable resident fixture with the current EVOP runner for testing."""

from __future__ import annotations

import argparse
from pathlib import Path

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build import compile_payload


SOURCE = ROOT / ".build/guest-resident-upgrade-lipt786_/working.flash"
RUNNER_OFFSET = 3072
RUNNER_SLOT = 752
COPY_COUNT_OFFSET = 112 + 0x16c


def patch(source: Path, output: Path) -> dict:
    image = bytearray(source.read_bytes())
    matches = [entry for entry in entries(image)
               if entry.name == "GCFIXD" and entry.status == 255
               and entry.length == 12288]
    if len(matches) != 1:
        raise RuntimeError("fixture lacks one active 12 KiB GCFIXD")
    runner, _ = compile_payload(ROOT / "payload/evo_program_runner.c",
                                output.parent / "relocated-runner-build")
    if len(runner) > RUNNER_SLOT or len(runner) & 3:
        raise RuntimeError("current EVOP runner exceeds its resident slot")
    start = 16 + matches[0].data + RUNNER_OFFSET
    count_at = 16 + matches[0].data + COPY_COUNT_OFFSET
    old_count = image[count_at:count_at + 4]
    if old_count != bytes.fromhex("4ff0a202") or len(runner) // 4 > 255:
        raise RuntimeError("resident boot copy instruction differs from fixture")
    image[count_at:count_at + 4] = bytes((0x4f, 0xf0, len(runner) // 4, 0x02))
    image[start:start + RUNNER_SLOT] = runner + \
        b"\xff" * (RUNNER_SLOT - len(runner))
    output.write_bytes(image)
    return {"flash": str(output), "runner_bytes": len(runner),
            "runner_data_vma": f"0x{matches[0].data + RUNNER_OFFSET:08x}",
            "scope": "host-patched disposable emulator fixture only"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(patch(SOURCE, args.output.resolve()))
