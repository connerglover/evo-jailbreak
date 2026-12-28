"""Build a small read-only probe for the physical EVCOL0 crash."""

from __future__ import annotations

import ast
import hashlib
from pathlib import Path

from build import ROOT, bytes_literal, compile_payload


EXPECTED_HOLDER_SHA256 = "ee06b317d980c544f7715ed25c2d44598d0bbfc23194d957481f17037e7e4459"
DATA_STAGES = (
    ("EVC1K0.py", "3f3b701e944a706751b01879642adfc28a2ec32902d6e8c4f3116807f36ece8e"),
    ("EVC1K1.py", "6443cb9e27daee7156d53a098504d81106d05607d14f24811fe432cf841186ec"),
)


def fnv(data: bytes) -> int:
    value = 2166136261
    for byte in data:
        value = ((value ^ byte) * 16777619) & 0xffffffff
    return value


def stage_bytes(path: Path, expected_sha256: str) -> bytes:
    source = path.read_bytes()
    if hashlib.sha256(source).hexdigest() != expected_sha256:
        raise RuntimeError(f"delivered stage changed: {path}")
    tree = ast.parse(source.decode("utf-8"))
    candidates = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and
                any(isinstance(target, ast.Name) and target.id == "payload"
                    for target in node.targets) and
                isinstance(node.value, ast.Call) and
                isinstance(node.value.func, ast.Name) and
                node.value.func.id == "bytearray" and
                len(node.value.args) == 1 and
                isinstance(node.value.args[0], ast.Constant) and
                isinstance(node.value.args[0].value, bytes)):
            candidates.append(node.value.args[0].value)
    if len(candidates) != 1:
        raise RuntimeError(f"delivered stage native payload not found: {path}")
    return candidates[0][-1024:]


def expected_holder() -> bytes:
    holder = (b"".join(stage_bytes(ROOT / "deliver" / name, digest)
                       for name, digest in DATA_STAGES) + bytes([255]) * 2048)
    if hashlib.sha256(holder).hexdigest() != EXPECTED_HOLDER_SHA256:
        raise RuntimeError("delivered compact EvoColor holder bytes changed")
    return holder


def build(output: Path) -> None:
    holder = expected_holder()
    expected = tuple(fnv(holder[i:i + 256]) for i in range(0, 4096, 256))
    erased = fnv(bytes([255]) * 256)
    payload, _ = compile_payload(ROOT / "payload/archive_stage0_status.S",
                                 ROOT / ".build/archive-stage0-status-build")
    if len(payload) != 320 or payload[256:] != bytes(64):
        raise RuntimeError("stage-0 status result buffer changed")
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
           "    print('STAGE0', result, hex(matching), hex(blank), hex(other))")
    if template.count(old) != 1:
        raise RuntimeError("loader output line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        "# Read EVCOL0's 4096-byte Archive target; no flash writes.\n" +
        "# STAGE0 42 <matching blocks> <erased blocks> <other blocks>.\n" +
        template.replace("__PAYLOAD_BYTES__", bytes_literal(payload)).replace(old, new),
        encoding="utf-8")
    print(output, hashlib.sha256(output.read_bytes()).hexdigest())


if __name__ == "__main__":
    build(ROOT / "deliver/EVCSTAT.py")
