"""Host-only EVCKPB progression plan for a guarded combined-hook manifest.

Checkpoint records here are reference bytes, not an Archive append schedule.
Their placement and guest controller remain to be designed and validated.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct

from install_checkpoint import decode_source, record


NAME = "EVCKPB"
FIRST_SEQUENCE = 25


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def payloads(manifest: dict, data: bytes, header: bytes, source: bytes) -> list[bytes]:
    if (sha(source) != manifest["source_sha256"] or
            sha(data) != manifest["data_sha256"] or
            sha(header) != manifest["header_sha256"]):
        raise ValueError("source or combined hook differs from stage manifest")
    stages = manifest["stages"]
    if not 4 <= len(stages) <= 230 or [s["index"] for s in stages] != list(range(len(stages))):
        raise ValueError("stages must have consecutive indices")
    if [s["label"] for s in stages] != (["data"] * (len(stages) - 3) +
                                        ["header-tail", "retire-old-GCFIXC", "header-magic"]):
        raise ValueError("data and terminal stage order differs")
    start, free, old = (int(manifest[key], 16) for key in
                        ("new_data_vma", "new_header_vma", "old_record_vma"))
    if free != start + len(data) or len(header) != 44 or old < 0:
        raise ValueError("combined hook geometry differs")
    result = []
    next_data = 0
    for stage in stages:
        address = int(stage["target_vma"], 16)
        length = stage["bytes"]
        if stage["label"] == "data":
            offset = address - start
            if (offset < next_data or offset < 0 or length <= 0 or
                    offset + length > len(data) or offset % 4 or length % 4 or
                    data[next_data:offset] != b"\xff" * (offset - next_data)):
                raise ValueError("data stage order, bound, or skipped bytes differ")
            wanted = data[offset:offset + length]
            next_data = offset + length
        elif stage["label"] == "header-tail" and address == free + 4 and length == 40:
            if data[next_data:] != b"\xff" * (len(data) - next_data):
                raise ValueError("non-erased data was skipped")
            wanted = header[4:]
        elif stage["label"] == "retire-old-GCFIXC" and address == int(manifest["layout"]["old_header"], 16) + 4 and length == 1:
            wanted = b"\0"
        elif stage["label"] == "header-magic" and address == free and length == 4:
            wanted = header[:4]
        else:
            raise ValueError("unexpected stage label or target")
        if stage.get("content_sha256", sha(wanted)) != sha(wanted):
            raise ValueError("stage content hash differs")
        for key in ("source", "program"):
            path = Path(stage[key])
            if not path.is_file() or sha(path.read_bytes()) != stage[f"{key}_sha256"]:
                raise ValueError(f"stage {stage['index']} {key} hash differs")
        result.append(wanted)
    return result


def build(manifest: dict, data: bytes, header: bytes, source: bytes) -> dict:
    wanted = payloads(manifest, data, header, source)
    stages = manifest["stages"]
    binding = {"format": "EVCKPB-combined-v1", "source_sha256": manifest["source_sha256"],
               "data_sha256": manifest["data_sha256"],
               "header_sha256": manifest["header_sha256"],
               "stage_manifest_sha256": sha(json.dumps(manifest, sort_keys=True,
                                                 separators=(",", ":")).encode()),
               "old_record_vma": manifest["old_record_vma"],
               "layout": manifest["layout"],
               "stages": [{key: stage[key] for key in
                           ("index", "label", "target_vma", "bytes",
                            "source_sha256", "program_sha256")}
                          | {"content_sha256": sha(part)}
                          for stage, part in zip(stages, wanted)]}
    digest = hashlib.sha256(json.dumps(binding, sort_keys=True,
                                        separators=(",", ":")).encode()).digest()
    checkpoints = []
    for next_stage in range(len(stages) + 1):
        sequence = FIRST_SEQUENCE + next_stage
        checkpoint_data, checkpoint_header = record(NAME, digest, next_stage, sequence)
        checkpoints.append({"next_stage": next_stage, "sequence": sequence,
                            "record_sha256": sha(checkpoint_data + checkpoint_header),
                            "data_hex": checkpoint_data.hex(),
                            "header_hex": checkpoint_header.hex()})
    return {"scope": "host-only plan; guest checkpoint placement pending",
            "manifest_sha256": digest.hex(), "stage_count": len(stages),
            "binding": binding, "checkpoints": checkpoints}


def read_checkpoint(data: bytes, header: bytes) -> tuple[bytes, int, int]:
    if (len(header) != 44 or header[:4] != b"2TE#" or header[4] != 255 or
            struct.unpack_from("<I", header, 16)[0] != len(data) or
            header[28:40] != record(NAME, b"\0" * 32, 0, 0)[1][28:40] or
            data[:20] != struct.pack("<5I", 1, 0x1101, 0x113, len(data) - 8, len(NAME)) or
            data[20:27] != NAME.encode() + b"\0" or data[-1] != 0):
        raise ValueError("damaged checkpoint record")
    tag = struct.unpack_from("<I", data, 27)[0]
    if tag >> 24 != 2 or tag & 0xffffff != len(data) - 32:
        raise ValueError("damaged checkpoint source length")
    return decode_source(data[31:-1])


def select(plan: dict, records: list[tuple[bytes, bytes]]) -> int:
    if not records:
        raise ValueError("missing initial checkpoint")
    for index, (data, header) in enumerate(records):
        digest, stage, sequence = read_checkpoint(data, header)
        if (data, header) != record(NAME, digest, stage, sequence):
            raise ValueError("damaged checkpoint record bytes")
        if digest.hex() != plan["manifest_sha256"]:
            raise ValueError("mismatched checkpoint manifest")
        if (stage != index or stage > plan["stage_count"] or
                sequence != FIRST_SEQUENCE + index):
            raise ValueError("duplicate or out-of-order checkpoint")
    return len(records) - 1


def classify(expected: bytes, observed: bytes) -> str:
    if len(expected) != len(observed) or not expected:
        raise ValueError("stage span length differs")
    if expected == observed:
        return "complete"
    if observed == b"\xff" * len(observed):
        return "erased"
    # Retirement is a one-byte status transition; data stages use whole words.
    if len(expected) == 1:
        return "erased" if observed == b"\xff" else "damaged"
    if len(expected) % 4:
        raise ValueError("stage span is not word-aligned")
    first = 0
    while first < len(expected) and expected[first:first + 4] == observed[first:first + 4]:
        first += 4
    return ("erased" if first == 0 else "word-prefix") if observed[first:] == b"\xff" * (len(expected) - first) else "damaged"


def action(plan: dict, records: list[tuple[bytes, bytes]], manifest: dict,
           data: bytes, header: bytes, source: bytes, flash: bytes) -> tuple[int, str]:
    wanted = payloads(manifest, data, header, source)
    if build(manifest, data, header, source)["manifest_sha256"] != plan["manifest_sha256"]:
        raise ValueError("stage plan binding differs")
    stage = select(plan, records)
    for prior in range(stage):
        item = manifest["stages"][prior]
        address = int(item["target_vma"], 16)
        if flash[16 + address:16 + address + len(wanted[prior])] != wanted[prior]:
            raise ValueError(f"completed stage {prior} differs")
    if stage == len(wanted):
        return stage, "done"
    item = manifest["stages"][stage]
    address = int(item["target_vma"], 16)
    observed = flash[16 + address:16 + address + len(wanted[stage])]
    state = classify(wanted[stage], observed)
    if state == "damaged":
        raise ValueError("current stage is damaged")
    return stage, state


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage_manifest", type=Path)
    parser.add_argument("source_flash", type=Path)
    parser.add_argument("combined_data", type=Path)
    parser.add_argument("combined_header", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output exists; use a fresh directory")
    plan = build(json.loads(args.stage_manifest.read_text()),
                 args.combined_data.read_bytes(), args.combined_header.read_bytes(),
                 args.source_flash.read_bytes())
    args.output.mkdir(parents=True)
    (args.output / "checkpoint-plan.json").write_text(json.dumps(plan, indent=2) + "\n")
    print(f"{plan['stage_count']} stages, {len(plan['checkpoints'])} reference checkpoints")
