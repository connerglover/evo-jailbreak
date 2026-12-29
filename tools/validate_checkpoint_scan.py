"""Check host recovery selection on disposable checkpoint flash snapshots."""

from __future__ import annotations

import json
from pathlib import Path
import argparse

from archive_checkpoint_scan import entries, select
from build_checkpoint_append_probe import FIXTURE_MANIFEST
from install_checkpoint import record
from validate_archive_chain import host_chain


def expect_error(flash: bytes, message: str) -> None:
    try:
        select(flash, FIXTURE_MANIFEST)
    except ValueError as exc:
        if message not in str(exc):
            raise RuntimeError(f"wrong rejection: {exc}") from exc
    else:
        raise RuntimeError(f"expected rejection containing {message!r}")


def validate(flash: bytes) -> dict:
    newest = select(flash, FIXTURE_MANIFEST)
    if newest is None or (newest.name, newest.next_stage, newest.sequence) != ("EA", 9, 25):
        raise RuntimeError("newest checkpoint selection differs")
    archive = {item.name: item for item in entries(flash)}
    retired = bytearray(flash)
    retired[16 + archive["EA"].header + 4] = 0
    selected = select(retired, FIXTURE_MANIFEST)
    if (selected is None or
            (selected.name, selected.next_stage, selected.sequence) !=
            ("EVCKPB", 8, 24)):
        raise RuntimeError("retired checkpoint selection differs")
    corrupt = bytearray(flash)
    source_start = archive["EA"].data + 25 + len("EA")
    digest_start = source_start + len("#EVCKP1 ")
    at = 16 + digest_start
    corrupt[at] = ord("0") if corrupt[at] != ord("0") else ord("1")
    expect_error(corrupt, "invalid checkpoint EA")
    try:
        select(flash, b"\x00" * 32)
    except ValueError as exc:
        if "manifest differs" not in str(exc):
            raise
    else:
        raise RuntimeError("wrong manifest was accepted")
    duplicate = bytearray(flash)
    free = host_chain(duplicate)[2]
    data, header = record("EVCKPC", FIXTURE_MANIFEST, 10, 25)
    if (duplicate[16 + free - len(data):16 + free + 44] !=
            b"\xff" * (len(data) + 44)):
        raise RuntimeError("duplicate checkpoint target is not erased")
    duplicate[16 + free - len(data):16 + free] = data
    duplicate[16 + free:16 + free + 44] = header
    expect_error(duplicate, "duplicate checkpoint sequence 25")
    result = {"newest": {"name": newest.name, "stage": newest.next_stage,
                          "sequence": newest.sequence},
              "after_retirement": {"name": selected.name,
                                   "stage": selected.next_stage,
                                   "sequence": selected.sequence},
              "corrupt_source_rejected": True,
              "wrong_manifest_rejected": True,
              "duplicate_sequence_rejected": True,
              "scope": "host-side oracle on disposable emulator flash"}
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("flash", type=Path,
                        help="disposable flash from validate_checkpoint_sequence.py")
    args = parser.parse_args()
    print(json.dumps(validate(args.flash.read_bytes()), indent=2))


if __name__ == "__main__":
    main()
