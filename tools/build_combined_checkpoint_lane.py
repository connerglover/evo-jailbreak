"""Plan a guarded EVCKPB Archive append lane below a measured chain.

Host model and compiled append sources only. The current hook stage manifest
must be rebuilt at the final lane boundary before any guest integration.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
import struct

from archive_checkpoint_scan import ARCHIVE_FLOOR, entries
from audit_launcher_registry import ROOT
from build import compile_payload
from build_combined_checkpoint_plan import classify, select, sha
from build_segmented_app_installer import fnv1a


def layout(source: bytes, plan: dict, hook_size: int) -> dict:
    if sha(source) != plan["binding"]["source_sha256"] or hook_size <= 0 or hook_size % 4:
        raise ValueError("source or hook size differs")
    present = entries(source)
    if not present:
        raise ValueError("Archive chain is empty")
    if len(present) + len(plan["checkpoints"]) > 64:
        raise ValueError("checkpoint lane exceeds Archive scanner record bound")
    initial_free = present[-1].data - 44
    positions = []
    cursor = initial_free
    for index, item in enumerate(plan["checkpoints"]):
        data, header = bytes.fromhex(item["data_hex"]), bytes.fromhex(item["header_hex"])
        if (item["next_stage"] != index or sha(data + header) != item["record_sha256"] or
                len(data) % 4 or len(header) != 44):
            raise ValueError("checkpoint record or stage order differs")
        positions.append({"index": index, "header": cursor,
                          "data": cursor - len(data), "size": len(data) + 44,
                          "record_fnv1a32": fnv1a(data + header)})
        cursor -= len(data) + 44
    hook_start = cursor - hook_size
    if (hook_start < ARCHIVE_FLOOR or
            source[16 + hook_start:16 + initial_free + 44] !=
            b"\xff" * (initial_free + 44 - hook_start)):
        raise ValueError("checkpoint lane or reserved hook span is occupied")
    if int(plan["binding"]["old_record_vma"], 16) not in {item.data for item in present}:
        raise ValueError("old hook is outside measured chain")
    return {"source_sha256": sha(source), "initial_free": initial_free,
            "initial_record_count": len(present),
            "initial_chain_sha256": sha(source[16 + initial_free + 44:]),
            "initial_headers": [(item.header,
                                 fnv1a(source[16 + item.header:16 + item.header + 44]))
                                for item in present],
            "final_hook_header": cursor, "hook_start": hook_start,
            "hook_size": hook_size, "positions": positions,
            "scope": "host lane reservation; hook stages require rebasing"}


def model_append(flash: bytes, plan: dict, lane: dict, count: int) -> bytes:
    if not 0 <= count <= len(lane["positions"]):
        raise ValueError("checkpoint count out of bounds")
    image = bytearray(flash)
    if sha(image[16 + lane["initial_free"] + 44:]) != lane["initial_chain_sha256"]:
        raise ValueError("measured Archive chain changed")
    for item, position in zip(plan["checkpoints"][:count], lane["positions"]):
        data, header = bytes.fromhex(item["data_hex"]), bytes.fromhex(item["header_hex"])
        segments = ((position["data"], data), (position["header"] + 4, header[4:]),
                    (position["header"], header[:4]))
        states = [classify(wanted, image[16 + address:16 + address + len(wanted)])
                  for address, wanted in segments]
        if "damaged" in states:
            raise ValueError("checkpoint lane is occupied or damaged")
        first_unfinished = next((i for i, state in enumerate(states)
                                 if state != "complete"), len(states))
        if any(state != "erased" for state in states[first_unfinished + 1:]):
            raise ValueError("checkpoint lane stage order differs")
        for address, wanted in segments[first_unfinished:]:
            image[16 + address:16 + address + len(wanted)] = wanted
    observed = entries(bytes(image))
    if (len(observed) != lane["initial_record_count"] + count or
            (count and [item.name for item in observed[-count:]] != ["EVCKPB"] * count)):
        raise ValueError("checkpoint Archive chain differs")
    for item, position in zip(plan["checkpoints"][:count], lane["positions"]):
        if image[16 + position["data"]:16 + position["header"] + 44] != \
                bytes.fromhex(item["data_hex"] + item["header_hex"]):
            raise ValueError("checkpoint bytes differ")
    records = [(bytes.fromhex(item["data_hex"]), bytes.fromhex(item["header_hex"]))
               for item in plan["checkpoints"][:count]]
    if count and select(plan, records) != count - 1:
        raise ValueError("checkpoint sequence differs")
    if image[16 + lane["hook_start"]:16 + lane["final_hook_header"] + 44] != \
            b"\xff" * (lane["hook_size"] + 44):
        raise ValueError("reserved hook target changed")
    return bytes(image)


def compile_append(plan: dict, lane: dict, index: int, output: Path) -> dict:
    """Compile one source-level append with exact boundary and chain guards."""
    position = lane["positions"][index]
    item = plan["checkpoints"][index]
    data, header = bytes.fromhex(item["data_hex"]), bytes.fromhex(item["header_hex"])
    template = (ROOT / "payload/archive_checkpoint_append.c.in").read_text()
    if len(data) != 124 or len(header) != 44:
        raise ValueError("EVCKPB record shape differs")
    def assign(name: str, raw: bytes) -> str:
        return "\n".join(f"    {name}[{i}] = 0x{word:08x}u;"
                         for i, word in enumerate(struct.unpack(f"<{len(raw)//4}I", raw)))
    checks = [f"    if (cursor != 0x{position['header']:08x}u) return TAG(45);",
              f"    for (uint32_t a = 0x{lane['hook_start']:08x}u; a < 0x{position['data']:08x}u; ++a)",
              "        if (*(volatile uint8_t *)(uintptr_t)a != 255u) return TAG(45);"]
    prior_checks = [f"    LANE_HASH(0x{address:08x}u, 44u, lane_value);\n"
                    f"    if (lane_value != 0x{fingerprint:08x}u) return TAG(45);"
                    for address, fingerprint in lane["initial_headers"]]
    prior_checks += [f"    LANE_HASH(0x{prior['data']:08x}u, {prior['size']}u, lane_value);\n"
                    f"    if (lane_value != 0x{prior['record_fnv1a32']:08x}u) return TAG(45);"
                    for prior in lane["positions"][:index]]
    if prior_checks:
        prior_checks.insert(0, "    uint32_t lane_value;")
    helper = ("#define LANE_HASH(address,size,out) do { \\\n"
              "    (out)=0x811c9dc5u; \\\n"
              "    for (uint32_t lane_i=0; lane_i<(size); ++lane_i) { \\\n"
              "        (out) ^= *(volatile uint8_t *)(uintptr_t)((address)+lane_i); \\\n"
              "        (out) *= 0x01000193u; \\\n"
              "    } \\\n"
              "} while (0)\n")
    anchor = "    if (found) return TAG(43);"
    if template.count(anchor) != 1:
        raise RuntimeError("checkpoint append template anchor differs")
    source_text = template.replace("uint32_t evo_entry(", helper + "\nuint32_t evo_entry(")
    name_guard = "if (status == 255u && record[7] == header[7] &&"
    if source_text.count(name_guard) != 1:
        raise RuntimeError("checkpoint duplicate guard anchor differs")
    source_text = source_text.replace(name_guard,
        f"if (status == 255u && cursor == 0x{position['header']:08x}u && "
        "record[7] == header[7] &&")
    source_text = source_text.replace(anchor, "\n".join(prior_checks) + "\n" +
                                      anchor + "\n" + "\n".join(checks))
    source_text = (source_text.replace("@DATA_BYTES@", str(len(data)))
                  .replace("@DATA_COUNT@", str(len(data)//4))
                  .replace("@WORD_ASSIGNMENTS@", assign("data", data) + "\n" +
                           assign("header", header)))
    output.mkdir(parents=True, exist_ok=False)
    source_file = output / f"append-{index:02d}.c"
    source_file.write_text(source_text)
    payload, _ = compile_payload(source_file, output / "native")
    return {"index": index, "source_sha256": sha(source_file.read_bytes()),
            "payload_sha256": sha(payload), "payload_bytes": len(payload)}
