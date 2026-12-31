"""Build a bounded EVOP carrier registry as an archived Python variable.

The EVOREG variable supplies titles and icon references to EVOMENU without
changing EVOP/1 carriers or their callback ABI. This is an offline packager;
it never opens USB.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import zlib

from build_evo_program import unpack
from package_resident_bundle_transfer import archived_wrapper, load_client


HEADER = struct.Struct("<4sHHI")
ENTRY = struct.Struct("<8s16s8sHHI")
ICON_HEADER = struct.Struct("<4sBBBBI")
NAME = re.compile(r"[A-Z][A-Z0-9_]{0,7}\Z")
TITLE = re.compile(r"[A-Z0-9 _-]{1,16}\Z")
MAX_PROGRAMS = 64


def encode_name(value: str, size: int) -> bytes:
    return value.encode("ascii").ljust(size, b"\0")


def color(value: object) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"0x[0-9a-fA-F]{4}", value):
        raise ValueError("icon colors must be four-digit RGB565 strings, such as 0x07ff")
    return int(value, 16)


def icon_source(binary: bytes) -> str:
    return "#EVIC1\n" + "".join(
        "#" + binary.hex()[at:at + 64] + "\n"
        for at in range(0, len(binary) * 2, 64))


def icon_pixels(path: Path) -> bytes:
    from PIL import Image

    with Image.open(path) as original:
        if original.size != (12, 12):
            raise ValueError("registry menu icon PNGs must be 12x12")
        image = original.convert("RGB")
    pixels = image.get_flattened_data() if hasattr(image, "get_flattened_data") else image.getdata()
    return b"".join(struct.pack("<H", ((red >> 3) << 11) |
                                ((green >> 2) << 5) | (blue >> 3))
                    for red, green, blue in pixels)


def bounded_icon_path(base: Path, value: object) -> Path:
    if not isinstance(value, str) or not value or Path(value).is_absolute():
        raise ValueError("icon PNG path must be relative")
    path = (base / value).resolve()
    if not path.is_relative_to(base) or not path.is_file():
        raise ValueError("icon PNG must exist inside the config directory")
    return path


def build(config: Path, output: Path) -> dict:
    settings = json.loads(config.read_text(encoding="utf-8"))
    rows = settings.get("programs") if isinstance(settings, dict) else None
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_PROGRAMS:
        raise ValueError("registry needs 1..64 programs")
    base = config.resolve().parent
    packed_rows = []
    index_rows = []
    seen = set()
    icon_assets: dict[str, bytes] = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("each registry program must be an object")
        name, title, icon = row.get("name"), row.get("title"), row.get("icon")
        if (not isinstance(name, str) or not NAME.fullmatch(name) or
                name in ("EVOMENU", "EVOREG") or name in seen or
                not isinstance(title, str) or not TITLE.fullmatch(title) or
                not isinstance(icon, str) or not NAME.fullmatch(icon)):
            raise ValueError("invalid or duplicate program name, title, or icon reference")
        seen.add(name)
        selected = color(row.get("selected_rgb565"))
        idle = color(row.get("idle_rgb565"))
        if selected == idle:
            raise ValueError("selected and idle icon colors must differ")
        selected_icon = row.get("selected_icon")
        idle_icon = row.get("idle_icon")
        if (selected_icon is None) != (idle_icon is None):
            raise ValueError("selected_icon and idle_icon must be supplied together")
        if selected_icon is not None:
            if icon in icon_assets:
                raise ValueError("icon asset name must be unique")
            pixels = (icon_pixels(bounded_icon_path(base, selected_icon)) +
                      icon_pixels(bounded_icon_path(base, idle_icon)))
            icon_assets[icon] = ICON_HEADER.pack(b"EVIC", 1, 12, 12, 0,
                                                 zlib.crc32(pixels)) + pixels
        relative = row.get("evop")
        if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
            raise ValueError("evop must be a relative container path")
        image_path = (base / relative).resolve()
        if not image_path.is_relative_to(base) or not image_path.is_file():
            raise ValueError("EVOP container must exist inside the config directory")
        image = image_path.read_bytes()
        unpack(image)
        checksum = struct.unpack_from("<I", image, 24)[0]
        packed_rows.append(ENTRY.pack(encode_name(name, 8),
                                      encode_name(title, 16),
                                      encode_name(icon, 8),
                                      selected, idle, checksum))
        index_rows.append({"name": name, "title": title, "icon": icon,
                           "selected_rgb565": f"0x{selected:04x}",
                           "idle_rgb565": f"0x{idle:04x}",
                           "evop_sha256": hashlib.sha256(image).hexdigest(),
                           "image_crc32": f"0x{checksum:08x}",
                           "icon_asset_sha256": hashlib.sha256(icon_assets[icon]).hexdigest()
                           if icon in icon_assets else None})
    body = b"".join(packed_rows)
    binary = HEADER.pack(b"EVRG", 1, len(rows), zlib.crc32(body)) + body
    source = "#EVREG1\n" + "".join(
        "#" + binary.hex()[at:at + 64] + "\n"
        for at in range(0, len(binary) * 2, 64))
    output.mkdir(parents=True, exist_ok=True)
    script = output / "EVOREG.py"
    script.write_text(source, encoding="ascii")
    client = load_client()
    wrapper = archived_wrapper(client, "EVOREG", source.encode("ascii"))
    parsed = client.cbor_loads(wrapper[:-2])
    if (client.evo_file_type(wrapper) != 15 or
            parsed["metaData"].get("type") != 15 or
            parsed["metaData"].get("flags") != 1 or
            parsed["data"] != client.build_appvar("EVOREG", source) or
            client.evo_checksum(wrapper[:-2]) != int.from_bytes(wrapper[-2:], "big")):
        raise RuntimeError("registry Archive wrapper failed verification")
    packaged = output / "EVOREG.8py2"
    packaged.write_bytes(wrapper)
    asset_wrappers = {}
    for name, binary_icon in icon_assets.items():
        asset_source = icon_source(binary_icon)
        (output / f"{name}.py").write_text(asset_source, encoding="ascii")
        asset_wrapper = archived_wrapper(client, name, asset_source.encode("ascii"))
        (output / f"{name}.8py2").write_bytes(asset_wrapper)
        asset_wrappers[name] = hashlib.sha256(asset_wrapper).hexdigest()
    result = {"format": "EVOREG/1", "programs": index_rows,
              "registry_bytes": len(binary),
              "registry_crc32": f"0x{zlib.crc32(body):08x}",
              "script_sha256": hashlib.sha256(script.read_bytes()).hexdigest(),
              "wrapper_sha256": hashlib.sha256(wrapper).hexdigest(),
              "icon_wrapper_sha256": asset_wrappers,
              "scope": "offline registry package; no USB or calculator validation"}
    (output / "registry-manifest.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.config.resolve(), args.output.resolve()), indent=2))


if __name__ == "__main__":
    main()
