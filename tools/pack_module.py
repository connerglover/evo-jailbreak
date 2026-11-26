"""Wrap MPY v5 bytecode as an archived TI-84 Evo OS 7.1 module (.8mp2)."""

from __future__ import annotations

import argparse
import pathlib
import re
import struct
import subprocess


def head(major: int, value: int) -> bytes:
    if value < 24:
        return bytes([(major << 5) | value])
    if value < 256:
        return bytes([(major << 5) | 24, value])
    if value < 65536:
        return bytes([(major << 5) | 25]) + value.to_bytes(2, "big")
    return bytes([(major << 5) | 26]) + value.to_bytes(4, "big")


def field(name: str, value: bytes) -> bytes:
    encoded = name.encode("ascii")
    return head(3, len(encoded)) + encoded + value


def integer(value: int) -> bytes:
    return head(0, value)


def byte_string(data: bytes) -> bytes:
    return head(2, len(data)) + data


def package(name: str, mpy: bytes) -> bytes:
    if not re.fullmatch(r"[A-Z][A-Z0-9_]{0,7}", name):
        raise ValueError("module name must be 1..8 uppercase characters")
    if len(mpy) > 0xFFFFFF or not mpy.startswith(b"M\x05\x03\x1f"):
        raise ValueError("module needs MPY v5 with cache lookup, Unicode, 31-bit small ints")
    inner = (struct.pack("<III", 0x213, 18 + len(name) + len(mpy), len(name))
             + name.encode("ascii") + b"\0"
             + struct.pack("<I", 0x02000000 | len(mpy)) + mpy + b"\0")
    tokens = bytearray()
    for char in name:
        token = 0xE800 + ord(char) - ord("A") if char.isalpha() else (
            0xE400 if char == "_" else 0xE401 + ord(char) - ord("0"))
        tokens.extend(struct.pack("<H", token))
    tokens.extend(b"\0\0")
    metadata = (b"\xbf" + field("type", integer(18))
                + field("version", integer(1)) + field("flags", integer(1))
                + field("name", byte_string(bytes(tokens))) + b"\xff")
    cbor = (b"\xbf" + field("metaData", metadata)
            + field("version", integer(1)) + field("size", integer(len(inner)))
            + field("data", byte_string(inner)) + b"\xff")
    n = max(0, len(cbor) - 3)
    checksum = 0
    for offset in range(0, (n // 2 - (n & 1)) * 2, 2):
        checksum ^= int.from_bytes(cbor[offset:offset + 2], "little")
    return cbor + checksum.to_bytes(2, "big")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=pathlib.Path)
    parser.add_argument("--name", required=True)
    parser.add_argument("--mpy-cross", type=pathlib.Path, required=True)
    parser.add_argument("--output", type=pathlib.Path)
    args = parser.parse_args()
    output = args.output or pathlib.Path(args.name + ".8mp2")
    scratch = pathlib.Path(__file__).resolve().parents[1] / ".build" / (args.name + ".mpy")
    output.parent.mkdir(parents=True, exist_ok=True)
    scratch.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(args.mpy_cross), "-mcache-lookup-bc", "-msmall-int-bits=31", "-s", args.name + ".py",
                    "-o", str(scratch), str(args.source)], check=True)
    output.write_bytes(package(args.name, scratch.read_bytes()))
    print(f"{output}: {output.stat().st_size} bytes")


if __name__ == "__main__":
    main()
