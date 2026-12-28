"""Build a read-only fingerprint probe for the staged custom icon holder."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from build import ROOT, bytes_literal, compile_payload
from build_stage0_status import fnv, stage_bytes


def expected_holder() -> bytes:
    manifest = json.loads((ROOT / "deliver/IconUpgrade14.json").read_text(encoding="utf-8"))
    if (manifest["diagnostic_line"] != "ARCHIVE 42 0 14 16524520" or
            manifest["holder_start_vma"] != "0x00fc14e8" or
            [stage["index"] for stage in manifest["stages"]] != [0, 1, 2, 4, 5]):
        raise RuntimeError("icon holder manifest changed")
    blocks = [stage_bytes(ROOT / stage["program"], stage["program_sha256"])
              for stage in manifest["stages"][:3]]
    for stage, block in zip(manifest["stages"][:3], blocks):
        if hashlib.sha256(block).hexdigest() != stage["content_sha256"]:
            raise RuntimeError(f"icon stage {stage['index']} content changed")
    return b"".join(blocks) + b"\xff" * 1024


def build(output: Path) -> str:
    holder = expected_holder()
    expected = tuple(fnv(holder[i:i + 256]) for i in range(0, 4096, 256))
    erased = fnv(b"\xff" * 256)
    source = (ROOT / "payload/archive_stage0_status.S").read_text(encoding="utf-8")
    if source.count("0x00fc2740") != 1:
        raise RuntimeError("status probe target placeholder changed")
    scratch = ROOT / ".build/icon-status-build"
    scratch.mkdir(parents=True, exist_ok=True)
    source_path = scratch / "icon_status.S"
    source_path.write_text(source.replace("0x00fc2740", "0x00fc14e8"), encoding="utf-8")
    payload, _ = compile_payload(source_path, scratch / "native")
    if len(payload) != 320 or payload[256:] != bytes(64):
        raise RuntimeError("status result buffer changed")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    old = "    print('NATIVE', entry())"
    new = ("    result = entry()\n"
           f"    expected = {expected!r}\n"
           f"    erased = {erased}\n"
           "    matching = 0\n"
           "    blank = 0\n"
           "    other = 0\n"
           "    if result == 42:\n"
           "        for i in range(16):\n"
           "            actual = read32(payload, 256 + 4 * i)\n"
           "            if actual == expected[i]:\n"
           "                matching |= 1 << i\n"
           "            if actual == erased:\n"
           "                blank |= 1 << i\n"
           "            if actual != expected[i] and actual != erased:\n"
           "                other |= 1 << i\n"
           "    print('ICONSTAT', result, hex(matching), hex(blank), hex(other))")
    if template.count(old) != 1:
        raise RuntimeError("loader output line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        "# Read 4096 Archive bytes at the icon holder; no flash writes.\n"
        "# ICONSTAT 42 <matching blocks> <erased blocks> <other blocks>.\n"
        + template.replace("__PAYLOAD_BYTES__", bytes_literal(payload)).replace(old, new),
        encoding="utf-8")
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    print(output, digest)
    return digest


if __name__ == "__main__":
    build(ROOT / "deliver/ICONSTAT.py")
