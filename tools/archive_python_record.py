"""Encode a small archived Python record using the observed OS 7.1 format.

This builds record bytes on the host. It does not transfer or write flash.
Only uppercase A-Z names and word-aligned source lengths are supported here.
"""

from __future__ import annotations

import struct


def encode(name: str, source: bytes) -> tuple[bytes, bytes]:
    if not 1 <= len(name) <= 8 or not name.isascii() or not name.isalpha() or not name.isupper():
        raise ValueError("Archive Python name must be 1-8 uppercase A-Z letters")
    if not source or b"\x00" in source or b"\r" in source:
        raise ValueError("source must be nonempty LF-only bytes without NUL")
    source = source.replace(b"\n", b"\r\n")
    if len(source) % 4:
        raise ValueError("source must be word-aligned after CRLF conversion")
    encoded_name = name.encode("ascii")
    logical_size = 18 + len(encoded_name) + len(source)
    data = (struct.pack("<IIIII", 1, 0x1101, 0x113, logical_size, len(encoded_name)) +
            encoded_name + b"\x00" + struct.pack("<I", 0x02000000 | len(source)) +
            source + b"\x00")
    if len(data) != 8 + logical_size or len(data) % 4:
        raise RuntimeError("Archive Python data encoding is not aligned")
    tokens = [0xE800 + ord(char) - ord("A") for char in name]
    header = (struct.pack("<7I", 0x23455432, 255, 0, 17, len(data), 8,
                          2 * len(encoded_name)) +
              struct.pack("<8H", *(tokens + [0] * (8 - len(tokens)))))
    if len(header) != 44:
        raise RuntimeError("Archive Python header size changed")
    return data, header
