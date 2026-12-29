"""Read the exact GDNEXT result line from an Evo screenshot.

Unknown glyphs, changed fonts, and missing or duplicate lines are errors.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from PIL import Image


PREFIX_SHA256 = "e4f67e4cb612abddcb3e6a29495eeb699963bdb27b8eae2d064c48476af8f65a"
DIGITS = {
    "0": "0fc1fe1c61c61a61a619619618e18e1fe0fc",
    "1": "03003803c03c0300300300300300300fc0fc",
    "2": "0fc1fe1861801c00e007003801c00e1fe1fe",
    "3": "0fc1fe1861861800f00f01801861861fe0fc",
    "4": "0c00e00f00f80dc0ce0c61fe1fe0c00c00c0",
    "5": "1fe1fe0060060fe1fe1801801801861fe0fc",
    "6": "0f80fc00e0060fe1fe1861861861861fe0fc",
    "7": "1fe1fe1801c00c00e0060070030038018018",
    "8": "0fc1fe1861861860fc1fe1861861861fe0fc",
    "9": "0fc1fe1861861861861fe1fc1801c00fc07c",
}
BY_PATTERN = {pattern: int(digit) for digit, pattern in DIGITS.items()}


def bitmap(image: Image.Image, x: int, y: int, width: int) -> bytes:
    return bytes(int(max(image.getpixel((xx, yy))) < 120)
                 for yy in range(y, y + 12)
                 for xx in range(x, x + width))


def digit_pattern(image: Image.Image, x: int, y: int) -> str:
    return "".join(f"{sum(1 << i for i in range(10)
                           if max(image.getpixel((x + i, row))) < 120):03x}"
                   for row in range(y, y + 12))


def decode(path: Path) -> int:
    with Image.open(path) as source:
        image = source.convert("RGB")
    if image.size != (320, 240):
        raise ValueError("calculator screenshot dimensions changed")
    matches = [y for y in range(0, 229)
               if hashlib.sha256(bitmap(image, 5, y, 70)).hexdigest() ==
               PREFIX_SHA256]
    if len(matches) != 1:
        raise ValueError("expected exactly one GDNEXT result line")
    y = matches[0]
    numbers = []
    for x in (75, 85, 95):
        pattern = digit_pattern(image, x, y)
        if pattern == "000" * 12:
            break
        if pattern not in BY_PATTERN:
            raise ValueError(f"unknown GDNEXT digit glyph at {x},{y}")
        numbers.append(BY_PATTERN[pattern])
    if not numbers:
        raise ValueError("GDNEXT result has no numeric value")
    value = int("".join(str(digit) for digit in numbers))
    if value not in (44, 45, 128) and not 64 <= value <= 114:
        raise ValueError(f"unexpected GDNEXT result {value}")
    return value
