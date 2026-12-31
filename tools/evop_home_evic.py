"""Bounded host conversion of archived EVIC/1 art to 64x64 Home RLE.

This prepares guest boot assets from the same 12x12 selected/idle records used
by EVOMENU. It does not read a calculator or perform Archive writes.
"""

from __future__ import annotations

import struct
import zlib

from home_icon import encode, hover_color_pair


EVIC_BYTES = 12 + 2 * 12 * 12 * 2
HOME_ASSET_SLOT = 2048


def parse_source(source: bytes) -> tuple[list[int], list[int]]:
    if len(source) > 2048:
        raise ValueError("EVIC source exceeds bound")
    source = source.replace(b"\r\n", b"\n")
    if b"\r" in source:
        raise ValueError("EVIC source contains a bare CR")
    lines = source.splitlines()
    if not lines or lines[0] != b"#EVIC1" or not 1 <= len(lines[1:]) <= 32:
        raise ValueError("EVIC source marker or row count differs")
    if any(not line.startswith(b"#") or len(line) < 2 or len(line) > 65 or
           any(byte not in b"0123456789abcdef" for byte in line[1:])
           for line in lines[1:]):
        raise ValueError("EVIC source has invalid hex rows")
    packed = b"".join(line[1:] for line in lines[1:])
    if len(packed) != 2 * EVIC_BYTES:
        raise ValueError("EVIC binary size differs")
    raw = bytes.fromhex(packed.decode("ascii"))
    magic, version, width, height, reserved, crc = struct.unpack_from("<4sBBBBI", raw)
    if ((magic, version, width, height, reserved) != (b"EVIC", 1, 12, 12, 0) or
            zlib.crc32(raw[12:]) != crc):
        raise ValueError("EVIC header or CRC differs")
    return (list(struct.unpack_from("<144H", raw, 12)),
            list(struct.unpack_from("<144H", raw, 300)))


def expand(pixels: list[int]) -> bytes:
    if len(pixels) != 144:
        raise ValueError("EVIC bitmap is not 12x12")
    scaled = [pixels[(y * 12 // 64) * 12 + (x * 12 // 64)]
              for y in range(64) for x in range(64)]
    palette = list(dict.fromkeys(scaled))
    if len(palette) > 256:
        raise ValueError("EVIC art exceeds Home palette")
    lookup = {color: at for at, color in enumerate(palette)}
    asset = encode(palette, [lookup[color] for color in scaled])
    if len(asset) > HOME_ASSET_SLOT:
        raise ValueError("expanded Home art exceeds 2 KiB slot")
    return asset


def convert(source: bytes) -> tuple[bytes, bytes, dict[str, int]]:
    selected, idle = parse_source(source)
    selected_home, idle_home = expand(selected), expand(idle)
    return selected_home, idle_home, hover_color_pair(selected_home, idle_home)
