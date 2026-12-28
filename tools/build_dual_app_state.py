"""Build a read-only physical launcher/Home state diagnostic."""

from __future__ import annotations

import hashlib
from pathlib import Path

from build import ROOT, bytes_literal, compile_payload


def build(output: Path) -> None:
    payload, _ = compile_payload(ROOT / "payload/dual_app_state.S",
                                 ROOT / ".build/dual-app-state-build")
    if len(payload) < 288 or payload[256:288] != bytes(32):
        raise RuntimeError("dual App state result buffer changed")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    old = "    print('NATIVE', entry())"
    new = ("    result = entry()\n"
           "    print('HEADERS', result, read32(payload, 256), read32(payload, 260))\n"
           "    print('APPS', result, read32(payload, 264), read32(payload, 268),\n"
           "          read32(payload, 272), read32(payload, 276))\n"
           "    print('VECTOR', result, read32(payload, 280), read32(payload, 284))")
    if template.count(old) != 1:
        raise RuntimeError("loader output line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        "# Read new and old Archive headers, two App launchers, Home counts and VTOR.\n" +
        "# Reads only; writes no flash or calculator variables.\n" +
        template.replace("__PAYLOAD_BYTES__", bytes_literal(payload)).replace(old, new),
        encoding="utf-8")
    print(output, hashlib.sha256(output.read_bytes()).hexdigest())


if __name__ == "__main__":
    build(ROOT / "deliver/APPSTATE.py")
