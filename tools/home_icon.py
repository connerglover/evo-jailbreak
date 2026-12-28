"""Encode the OS 7.1.0.4421 Home icon's 64x64 indexed RLE asset.

The format was checked against the four 64x64 assets at 0x534252..0x534af2.
This module does not access a calculator. PNG input requires Pillow.
"""

from __future__ import annotations

import argparse
import struct
from pathlib import Path


def decode(asset: bytes) -> tuple[list[int], list[int]]:
    kind, width, height, transparent, count = struct.unpack_from("<5H", asset)
    if (kind, width, height, transparent) != (2, 64, 64, 0) or not 1 <= count <= 256:
        raise ValueError("not a 64x64 Evo Home icon")
    palette = list(struct.unpack_from(f"<{count}H", asset, 10))
    data = asset[10 + count * 2:]
    if len(data) % 2:
        raise ValueError("truncated icon run")
    pixels = []
    for length_code, index in zip(data[::2], data[1::2]):
        if index >= count or (length_code != 0 and length_code < 128):
            raise ValueError("invalid icon run")
        pixels.extend([index] * (1 if length_code == 0 else length_code - 126))
        if len(pixels) > 4096:
            raise ValueError("icon has too many pixels")
    if len(pixels) != 4096:
        raise ValueError("icon does not fill 64x64")
    return palette, pixels


def encode(palette: list[int], pixels: list[int]) -> bytes:
    if not 1 <= len(palette) <= 256 or len(pixels) != 4096:
        raise ValueError("icon needs 1..256 colors and 4096 pixels")
    result = bytearray(struct.pack("<5H", 2, 64, 64, 0, len(palette)))
    result += struct.pack(f"<{len(palette)}H", *palette)
    at = 0
    while at < len(pixels):
        index = pixels[at]
        if not 0 <= index < len(palette):
            raise ValueError("pixel index outside palette")
        end = at + 1
        while end < len(pixels) and pixels[end] == index and end - at < 129:
            end += 1
        length = end - at
        result += bytes((0 if length == 1 else length + 126, index))
        at = end
    if decode(bytes(result)) != (palette, pixels):
        raise RuntimeError("icon RLE round-trip failed")
    return bytes(result)


def rgb565(rgb: tuple[int, int, int]) -> int:
    r, g, b = rgb
    return ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)


def from_png(path: Path) -> bytes:
    from PIL import Image
    image = Image.open(path).convert("RGB")
    if image.size != (64, 64):
        raise ValueError("Home icon PNG must be 64x64")
    colors = [rgb565(pixel) for pixel in image.getdata()]
    palette = list(dict.fromkeys(colors))
    if len(palette) > 256:
        raise ValueError("Home icon needs at most 256 RGB565 colors")
    lookup = {color: i for i, color in enumerate(palette)}
    return encode(palette, [lookup[color] for color in colors])


def example_icon() -> bytes:
    # Original dark-navy tile with a cyan diamond and yellow center.
    pixels = []
    for y in range(64):
        for x in range(64):
            distance = abs(x - 32) + abs(y - 32)
            pixels.append(2 if distance < 11 else 1 if distance < 26 else 0)
    return encode([0x182D, 0x07FF, 0xFFE0], pixels)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--png", type=Path, help="64x64 PNG input")
    parser.add_argument("--example", action="store_true",
                        help="generate an original cyan diamond icon")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if (args.png is None) == (not args.example):
        parser.error("choose exactly one of --png and --example")
    asset = from_png(args.png) if args.png is not None else example_icon()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(asset)
    print(f"{args.output}: {len(asset)} bytes")


if __name__ == "__main__":
    main()
