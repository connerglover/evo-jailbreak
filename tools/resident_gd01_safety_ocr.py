"""Decode only the pinned GD1SAFE result line from a calculator screenshot."""

from __future__ import annotations

import hashlib
from pathlib import Path

from PIL import Image

from resident_status_ocr import BY_PATTERN, bitmap, digit_pattern


PREFIX_SHA256 = "cb1c7966c0f298b7fe8c9fdf3b71507479c137180f546c901bfe036014e93410"


def decode_safety(path: Path) -> int:
    with Image.open(path) as source:
        image = source.convert("RGB")
    if image.size != (320, 240):
        raise ValueError("calculator screenshot dimensions changed")
    matches = [y for y in range(0, 229) if
               hashlib.sha256(bitmap(image, 5, y, 80)).hexdigest() == PREFIX_SHA256]
    if len(matches) != 1:
        raise ValueError("expected exactly one GD1SAFE result line")
    y = matches[0]
    digits = []
    for x in (85, 95):
        pattern = digit_pattern(image, x, y)
        if pattern not in BY_PATTERN:
            raise ValueError(f"unknown GD1SAFE digit glyph at {x},{y}")
        digits.append(BY_PATTERN[pattern])
    value = digits[0] * 10 + digits[1]
    if value not in (42, 43, 44, 45, 46, 47):
        raise ValueError(f"unexpected GD1SAFE result {value}")
    return value
