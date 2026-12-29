"""Exercise a second authored icon palette on host-patched emulator flash.

This checks GCBOOT hover configurability; it is not a guest installer test.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image

from audit_launcher_registry import ROOT
from build_gc_boot_record import build
from home_icon import decode, encode, example_icon, from_png, hover_color_pair
from probe_current_icon_gc import records


def rgb565(value: int) -> tuple[int, int, int]:
    r, g, b = value >> 11, (value >> 5) & 63, value & 31
    return ((r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2))


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installed_flash", type=Path)
    args = parser.parse_args()
    output = Path(tempfile.mkdtemp(prefix="gc-hover-pair-", dir=ROOT / ".build"))
    palette, indices = decode(example_icon())
    selected_asset = encode([palette[0], 0x07e0, palette[2]], indices)
    idle_asset = encode([palette[0], 0xf81f, palette[2]], indices)
    altered = indices.copy()
    altered[32 * 64 + 32] = 0
    try:
        hover_color_pair(selected_asset,
                         encode([palette[0], 0xf81f, palette[2]], altered))
    except ValueError:
        pass
    else:
        raise RuntimeError("a changing icon shape was accepted as a palette swap")
    paths = {}
    for label, asset in (("selected", selected_asset), ("idle", idle_asset)):
        icon_palette, icon_indices = decode(asset)
        png = output / f"{label}.png"
        image = Image.new("RGB", (64, 64))
        image.putdata([rgb565(icon_palette[index]) for index in icon_indices])
        image.save(png)
        if from_png(png) != asset:
            raise RuntimeError(f"{label} PNG did not round-trip")
        paths[label] = png
    data, header, metadata = build(output / "record", runner=True,
                                   selected_icon_png=paths["selected"],
                                   idle_icon_png=paths["idle"])
    if metadata["hover_colors"] != {"corner": 0x182d,
                                      "selected": 0x07e0,
                                      "idle": 0xf81f,
                                      "palette_offset": 12,
                                      "changed_pixels": 1080}:
        raise RuntimeError("hover colors did not match the PNG pair")
    original = args.installed_flash.resolve().read_bytes()
    record_set = records(original)
    icon = record_set["ICOAPP"]
    boot = record_set["GCBOOT"]
    if (icon["status"] != 255 or boot["status"] != 255 or
            icon["length"] != 4096 or boot["length"] != len(data) or
            original[16 + icon["data"] + 2048:
                     16 + icon["data"] + 2048 + len(example_icon())] != example_icon()):
        raise RuntimeError("input is not the installed example-icon runner fixture")
    flash_bytes = bytearray(original)
    icon_at = 16 + icon["data"] + 2048
    flash_bytes[icon_at:icon_at + len(selected_asset)] = selected_asset
    boot_at = 16 + boot["data"]
    flash_bytes[boot_at:boot_at + len(data)] = data
    if (flash_bytes[16 + 0x380000:16 + 0x680000] !=
            original[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("synthetic fixture changed signed images")
    flash = output / "working.flash"
    flash.write_bytes(flash_bytes)
    command = [sys.executable, str(ROOT / "tools/validate_gc_hover_icon.py"),
               str(flash), "--selected-color", "0x07e0",
               "--idle-color", "0xf81f"]
    report = json.loads(subprocess.check_output(command, text=True, cwd=ROOT))
    if report["changed_icon_pixels"] != 1080 or not report["archive_unchanged"]:
        raise RuntimeError("second icon palette did not follow focus")
    summary = {"hover": metadata["hover_colors"],
               "record_data_sha256": hashlib.sha256(data).hexdigest(),
               "icon_asset_sha256": hashlib.sha256(selected_asset).hexdigest(),
               "runner_proof": report,
               "scope": "host-patched synthetic icon and GCBOOT in emulator only",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
