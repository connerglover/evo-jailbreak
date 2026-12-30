"""Encode the OS 7.1.0.4421 Home icon's 64x64 indexed RLE asset.

The format was checked against the four 64x64 assets at 0x534252..0x534af2.
This module does not access a calculator. PNG input requires Pillow.
"""

from __future__ import annotations

import argparse
import json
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
    pixels = (image.get_flattened_data() if hasattr(image, "get_flattened_data")
              else image.getdata())
    colors = [rgb565(pixel) for pixel in pixels]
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


def rgb888(color: int) -> tuple[int, int, int]:
    """Expand RGB565 without changing its bits on a PNG round trip."""
    return ((color >> 11) << 3, ((color >> 5) & 63) << 2,
            (color & 31) << 3)


def write_example_pair(directory: Path) -> dict[str, object]:
    """Write the original EvoColor selected/idle art as editable PNGs."""
    from PIL import Image

    selected = example_icon()
    palette, indices = decode(selected)
    idle = encode([palette[0], 0x035A, palette[2]], indices)
    directory.mkdir(parents=True, exist_ok=True)
    paths = {"selected": directory / "selected.png",
             "idle": directory / "idle.png"}
    for label, asset in (("selected", selected), ("idle", idle)):
        colors, pixels = decode(asset)
        image = Image.new("RGB", (64, 64))
        image.putdata([rgb888(colors[index]) for index in pixels])
        image.save(paths[label])
        if from_png(paths[label]) != asset:
            raise RuntimeError(f"{label} PNG changed the RGB565 icon")
    return {"selected_png": str(paths["selected"]),
            "idle_png": str(paths["idle"]),
            "hover": hover_color_pair(selected, idle)}


def hover_color_pair(selected_asset: bytes, idle_asset: bytes) -> dict[str, int]:
    """Extract a reversible one-color focus change from two 64x64 icons.

    Home only decodes the selected asset when building the row. The RAM hover
    routine can safely recolor it when each selected RGB565 value has one idle
    counterpart, exactly one color changes, and the top-left pixel is stable.
    """
    selected_palette, selected_indices = decode(selected_asset)
    idle_palette, idle_indices = decode(idle_asset)
    selected = [selected_palette[index] for index in selected_indices]
    idle = [idle_palette[index] for index in idle_indices]
    mapping: dict[int, int] = {}
    reverse: dict[int, int] = {}
    for before, after in zip(selected, idle):
        if before in mapping and mapping[before] != after:
            raise ValueError("one selected color maps to multiple idle colors")
        if after in reverse and reverse[after] != before:
            raise ValueError("idle colors cannot merge selected colors")
        mapping[before] = after
        reverse[after] = before
    changes = [(before, after) for before, after in mapping.items()
               if before != after]
    if len(changes) != 1 or selected[0] != idle[0]:
        raise ValueError("hover icons need one changed accent and an unchanged corner")
    before, after = changes[0]
    if before == selected[0] or after == selected[0]:
        raise ValueError("hover accent cannot be the corner color")
    return {"corner": selected[0], "selected": before, "idle": after,
            "palette_offset": 10 + 2 * selected_palette.index(before),
            "changed_pixels": sum(a != b for a, b in zip(selected, idle))}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--png", type=Path, help="64x64 PNG input")
    mode.add_argument("--example", action="store_true",
                      help="generate an original cyan diamond icon")
    mode.add_argument("--example-pair", type=Path,
                      help="write editable selected.png and idle.png")
    mode.add_argument("--inspect-pair", nargs=2, type=Path,
                      metavar=("SELECTED", "IDLE"),
                      help="validate one-color hover pair without a flash build")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.example_pair is not None or args.inspect_pair is not None:
        if args.output is not None:
            parser.error("--output is only for --png or --example")
        try:
            result = (write_example_pair(args.example_pair)
                      if args.example_pair is not None else
                      hover_color_pair(from_png(args.inspect_pair[0]),
                                       from_png(args.inspect_pair[1])))
        except ValueError as exc:
            parser.error(str(exc))
        print(json.dumps(result, indent=2))
        return
    if args.output is None:
        parser.error("--png and --example need --output")
    asset = from_png(args.png) if args.png is not None else example_icon()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(asset)
    print(f"{args.output}: {len(asset)} bytes")


if __name__ == "__main__":
    main()
