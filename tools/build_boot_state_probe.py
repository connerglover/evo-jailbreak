"""Build a read-only post-boot diagnostic for the reported hardware layout."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

from build import ROOT, bytes_literal, compile_payload


RESULT_OFFSET = 256


def build(output: Path) -> tuple[int, str]:
    payload, _ = compile_payload(ROOT / "payload/boot_state_probe.S",
                                 ROOT / ".build/boot-state-probe-build")
    if len(payload) < RESULT_OFFSET + 16 or payload[RESULT_OFFSET:RESULT_OFFSET + 16] != bytes(16):
        raise RuntimeError("boot-state result slot is missing or not zeroed")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    text = template.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
    old = "    print('NATIVE', entry())"
    new = ("    result = entry()\n"
           "    holder = read32(payload, 256)\n"
           "    boot = read32(payload, 260)\n"
           "    launcher = read32(payload, 264)\n"
           "    vector = read32(payload, 268)\n"
           "    print('BOOT', result, holder, boot, launcher, vector)")
    if text.count(old) != 1:
        raise RuntimeError("loader output line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("# Read-only boot-state probe for OS 7.1.0.4421 and the reported ten-record layout.\n" +
                      text.replace(old, new), encoding="utf-8")
    return len(payload), hashlib.sha256(payload).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "deliver/BootState10.py")
    args = parser.parse_args()
    length, digest = build(args.output.resolve())
    print(f"{args.output}: {length} native bytes, SHA-256 {digest}")
    print("Output: BOOT 42 <APPIMG header> <BOOTMARK header> <launcher ptr> <VTOR>")


if __name__ == "__main__":
    main()
