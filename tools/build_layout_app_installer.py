"""Build a layout-specific unsigned Archive App installer from ARCHIVE output.

This produces a calculator Python program for the pinned Evo OS. Emulator
validation is separate; physical installation remains unverified.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import tempfile

from audit_launcher_registry import ROOT, audit
from build import compile_payload
from build_unsigned_app_image import build_image
from relocate_stock_smartpad import build_image as relocate_smartpad
from validate_archive_wrap import run
from validate_unsigned_archive_app import encoded


HOLDER_SEED_SHA256 = "1fb9492f92090c84f6d5a0899f707cdba6fe9f7dcb4ce708cfe0b12371df5a05"
BOOT_SEED_SHA256 = "4596b731dfe6cf3669a4fe3bd463bf85880fea9b6155ddceea3ffdf2c4afd386"
LAYOUT_LINE = re.compile(r"ARCHIVE\s+42\s+(\d+)\s+(\d+)\s+(\d+)\s*", re.IGNORECASE)


def parse_layout(line: str) -> tuple[int, int]:
    match = LAYOUT_LINE.fullmatch(line.strip())
    if not match:
        raise ValueError("expected the calculator line: ARCHIVE 42 <status> <count> <address>")
    status, count, header = map(int, match.groups())
    if status != 0:
        raise ValueError(f"Archive diagnostic status {status}; installation target is not ready")
    if (not 0 <= count <= 64 or not 0x680000 + 2092 <= header <= 0xFFFFD4 or
            header % 4):
        raise ValueError("Archive count or next-header address is outside the supported range")
    return count, header


def checked_seed(path: Path, expected_sha256: str) -> bytes:
    contents = path.read_bytes()
    if hashlib.sha256(contents).hexdigest() != expected_sha256:
        raise RuntimeError(f"guest-derived seed changed: {path}")
    return contents


def build_installer(line: str, bundle: Path, output: Path, *, source: Path | None = None,
                    name: str = "EvoColor", stock_smartpad: bool = False,
                    holder_size: int = 1536,
                    embedded_images: tuple[tuple[int, bytes], ...] = (),
                    dynamic_archive_count: bool = False) -> dict:
    count, header = parse_layout(line)
    audit(bundle)
    if stock_smartpad and source is not None:
        raise ValueError("choose either original source or relocated stock SmartPad")
    if not 1536 <= holder_size <= 24 * 1024 or holder_size % 4:
        raise ValueError("holder size must be a multiple of four from 1536 to 24576 bytes")
    holder_seed = checked_seed(ROOT / "payload/archive_app_holder_seed.bin",
                               HOLDER_SEED_SHA256)
    boot_seed = checked_seed(ROOT / "payload/archive_boot_record_seed.bin",
                             BOOT_SEED_SHA256)
    if (len(holder_seed) != 1580 or len(boot_seed) != 156 or
            holder_seed[1536:1540] != b"2TE#" or
            struct.unpack_from("<I", holder_seed, 1536 + 16)[0] != 1536 or
            holder_seed[20:27] != b"APPIMG\0" or
            boot_seed[112:116] != b"2TE#" or
            struct.unpack_from("<I", boot_seed, 112 + 16)[0] != 384 or
            boot_seed[20:28] != b"BOOTMARK"):
        raise RuntimeError("guest-derived Archive seed structure changed")
    holder_start = header - holder_size
    boot_header = holder_start - 44
    start = boot_header - 512
    if start < 0x680000:
        raise ValueError("not enough Archive address space for holder and hook")
    image_vma = holder_start + 128
    record_vma = image_vma + 0x40
    scratch = Path(tempfile.mkdtemp(prefix="layout-app-build-", dir=ROOT / ".build"))
    if stock_smartpad:
        image, app_manifest = relocate_smartpad(bundle, image_vma)
        title = "EVOAPP"
        image_source = "relocated_stock_smartpad"
    else:
        native_source = (source or ROOT / "payload/evo_color_app.c").resolve()
        image, app_manifest = build_image(native_source, scratch / "app-build", image_vma,
                                          name=name)
        title = name
        image_source = str(native_source)
    title_bytes = title.encode("ascii") + b"\0"
    if len(title_bytes) > 64 or 128 + len(image) > holder_size or app_manifest["signature_tlv_present"]:
        raise ValueError("App title or image exceeds the unsigned Archive holder")
    holder_data = bytearray(holder_seed[:1536] + b"\xff" * (holder_size - 1536))
    struct.pack_into("<I", holder_data, 12, holder_size - 8)
    holder_data[128:128 + len(image)] = image
    occupied = [(128, 128 + len(image))]
    for offset, extra_image in embedded_images:
        end = offset + len(extra_image)
        if (offset % 4 or not extra_image or offset < 1536 or end > holder_size or
                any(offset < prior_end and end > prior_start
                    for prior_start, prior_end in occupied)):
            raise ValueError("embedded image is unaligned, overlapping, or outside holder")
        holder_data[offset:end] = extra_image
        occupied.append((offset, end))
    holder_header = bytearray(holder_seed[1536:])
    struct.pack_into("<I", holder_header, 16, holder_size)
    holder_record = bytes(holder_data + holder_header)

    title_offset = 304 if dynamic_archive_count else 288
    if dynamic_archive_count and len(title_bytes) > 352 - title_offset:
        raise ValueError("dynamic hook title overlaps the SysTick code")
    title_vma, tick_vma = start + title_offset, start + 352
    hook, hook_disassembly = compile_payload(
        ROOT / "payload/archive_boot_home_tile.S", scratch / "hook-build",
        (f"EVO_UNSIGNED_APP_RECORD=0x{record_vma:08x}",
         f"EVO_HOME_TITLE_VMA=0x{title_vma:08x}",
         f"EVO_HOME_TICK_VMA=0x{tick_vma | 1:08x}",
         f"EVO_ARCHIVE_BOOT_HEADER=0x{boot_header:08x}",
         f"EVO_ARCHIVE_RECORDS_ABOVE={count + 1}",
         "EVO_ARCHIVE_CONTINUE=1") +
        (("EVO_DYNAMIC_ARCHIVE_COUNT=1",) if dynamic_archive_count else ()))
    tick, tick_disassembly = compile_payload(
        ROOT / "payload/systick_home_tile.S", scratch / "tick-build")
    if len(hook) > title_offset - 112 or len(tick) > 160:
        raise RuntimeError(f"boot hook ({len(hook)}) or tick ({len(tick)}) code exceeds the Archive record")
    (scratch / "hook-disassembly.txt").write_text(hook_disassembly, encoding="utf-8")
    (scratch / "tick-disassembly.txt").write_text(tick_disassembly, encoding="utf-8")
    boot_data = bytearray(b"\xff" * 512)
    boot_data[:112] = boot_seed[:112]
    struct.pack_into("<I", boot_data, 104, (start + 112) | 1)
    boot_data[112:112 + len(hook)] = hook
    boot_data[title_offset:title_offset + len(title_bytes)] = title_bytes
    boot_data[352:352 + len(tick)] = tick
    boot_meta = bytearray(boot_seed[112:])
    struct.pack_into("<I", boot_meta, 16, 512)
    boot_record = bytes(boot_data + boot_meta)

    template = (ROOT / "payload/archive_install_unsigned_app.S.in").read_text(encoding="utf-8")
    assembly = ("#define EVO_LARGE_HOLDER 1\n" if holder_size > 1536 else "") + (
                f"#define EVO_EXPECTED_ARCHIVE_COUNT {count}\n"
                f"#define EVO_EXPECTED_ARCHIVE_HEADER 0x{header:08x}\n" + template)
    for key, value, occurrences in (("@HOLDER_TARGET@", f"0x{holder_start:08x}", 2),
                                    ("@HOLDER_SIZE@", str(len(holder_record)), 3),
                                    ("@HOLDER_BYTES@", encoded(holder_record), 1),
                                    ("@BOOT_TARGET@", f"0x{start:08x}", 2),
                                    ("@BOOT_SIZE@", str(len(boot_record)), 2),
                                    ("@BOOT_BYTES@", encoded(boot_record), 1)):
        if assembly.count(key) != occurrences:
            raise RuntimeError(f"installer template placeholder changed: {key}")
        assembly = assembly.replace(key, value)
    installer_source = scratch / "installer.S"
    installer_source.write_text(assembly, encoding="utf-8")
    output.parent.mkdir(parents=True, exist_ok=True)
    run(scratch / "build.txt", "python", str(ROOT / "tools/build.py"),
        str(installer_source), "--output", str(output))
    manifest = {"diagnostic_line": line.strip(), "preexisting_headers": count,
                "next_header_vma": f"0x{header:08x}",
                "holder_size": holder_size,
                "holder_start_vma": f"0x{holder_start:08x}",
                "boot_start_vma": f"0x{start:08x}",
                "app_record_vma": f"0x{record_vma:08x}",
                "app_source": image_source, "image_manifest": app_manifest,
                "embedded_images": [{"offset": offset, "bytes": len(contents),
                                     "sha256": hashlib.sha256(contents).hexdigest()}
                                    for offset, contents in embedded_images],
                "dynamic_archive_count": dynamic_archive_count,
                "image_sha256": hashlib.sha256(image).hexdigest(),
                "installer_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
                "scratch_dir": str(scratch),
                "scope": "layout-specific candidate; emulator validation and hardware testing separate"}
    output.with_suffix(".json").write_text(json.dumps(manifest, indent=2) + "\n",
                                           encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layout", required=True,
                        help="exact ARCHIVE 42 0 <count> <address> line from ArchiveLayout.py")
    parser.add_argument("--bundle", type=Path,
                        default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source", type=Path, help="original native C or Thumb App source")
    parser.add_argument("--name", default="EvoColor")
    parser.add_argument("--stock-smartpad", action="store_true")
    parser.add_argument("--holder-size", type=int, default=1536,
                        help="Archive holder data bytes (1536..24576, multiple of four)")
    parser.add_argument("--dynamic-archive-count", action="store_true",
                        help="count active older Archive headers at boot (emulator tested)")
    args = parser.parse_args()
    try:
        manifest = build_installer(args.layout, args.bundle.resolve(), args.output.resolve(),
                                   source=args.source, name=args.name,
                                   stock_smartpad=args.stock_smartpad,
                                   holder_size=args.holder_size,
                                   dynamic_archive_count=args.dynamic_archive_count)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
