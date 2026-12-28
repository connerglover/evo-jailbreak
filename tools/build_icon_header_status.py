"""Build a read-only probe for the 44-byte staged icon Archive header."""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

from build import ROOT, bytes_literal, compile_payload


HEADER_VMA = 0x00FC24E8
SOURCE = """/* Copy only the candidate Archive header into this SRAM payload. */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push {r4-r6,lr}
    ldr r0,=0x00382504
    ldr r1,[r0]
    ldr r2,=0xf0002500
    cmp r1,r2
    bne wrong_os
    ldr r0,=0x00384a5c
    ldr r1,[r0]
    ldr r2,=0xb08db5f0
    cmp r1,r2
    bne wrong_os
    ldr r4,=0x00fc24e8
    adr r5,result
    movs r6,#11
copy_next:
    ldr r0,[r4],#4
    str r0,[r5],#4
    subs r6,#1
    bne copy_next
    movs r0,#85
    pop {r4-r6,pc}
wrong_os:
    movs r0,#89
    pop {r4-r6,pc}
.ltorg
.org 256
result:
    .space 44
"""


def expected_header() -> bytes:
    manifest = json.loads((ROOT / "deliver/IconUpgrade14.json").read_text(encoding="utf-8"))
    stage = next(stage for stage in manifest["stages"] if stage["index"] == 4)
    if (manifest["diagnostic_line"] != "ARCHIVE 42 0 14 16524520" or
            int(stage["target_vma"], 16) != HEADER_VMA or stage["bytes"] != 44):
        raise RuntimeError("icon header manifest changed")
    source = (ROOT / stage["program"]).read_bytes()
    if hashlib.sha256(source).hexdigest() != stage["program_sha256"]:
        raise RuntimeError("delivered icon header stage changed")
    tree = ast.parse(source.decode("utf-8"))
    candidates = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and
                any(isinstance(target, ast.Name) and target.id == "payload"
                    for target in node.targets) and
                isinstance(node.value, ast.Call) and
                isinstance(node.value.func, ast.Name) and node.value.func.id == "bytearray" and
                len(node.value.args) == 1 and
                isinstance(node.value.args[0], ast.Constant) and
                isinstance(node.value.args[0].value, bytes)):
            candidates.append(node.value.args[0].value)
    if len(candidates) != 1:
        raise RuntimeError("icon header stage native payload not found")
    header = candidates[0][-44:]
    if hashlib.sha256(header).hexdigest() != stage["content_sha256"]:
        raise RuntimeError("icon header bytes changed")
    return header


def build(output: Path) -> str:
    expected = expected_header()
    scratch = ROOT / ".build/icon-header-status-build"
    scratch.mkdir(parents=True, exist_ok=True)
    source = scratch / "icon_header_status.S"
    source.write_text(SOURCE, encoding="utf-8")
    payload, _ = compile_payload(source, scratch / "native")
    if len(payload) != 300 or payload[256:] != bytes(44):
        raise RuntimeError("header result slot changed")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    old = "    print('NATIVE', entry())"
    new = ("    result = entry()\n"
           f"    expected = {tuple(int.from_bytes(expected[i:i + 4], 'little') for i in range(0, 44, 4))!r}\n"
           "    matching = 0\n"
           "    blank = 0\n"
           "    other = 0\n"
           "    if result == 42:\n"
           "        for i in range(11):\n"
           "            actual = read32(payload, 256 + 4 * i)\n"
           "            if actual == expected[i]:\n"
           "                matching |= 1 << i\n"
           "            if actual == 0xffffffff:\n"
           "                blank |= 1 << i\n"
           "            if actual != expected[i] and actual != 0xffffffff:\n"
           "                other |= 1 << i\n"
           "    print('ICONHEAD', result, hex(matching), hex(blank), hex(other))")
    if template.count(old) != 1:
        raise RuntimeError("loader output line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("# Read the 44-byte icon Archive header; no flash writes.\n" +
                      template.replace("__PAYLOAD_BYTES__", bytes_literal(payload)).replace(old, new),
                      encoding="utf-8")
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    print(output, digest)
    return digest


if __name__ == "__main__":
    build(ROOT / "deliver/ICONHEAD.py")
