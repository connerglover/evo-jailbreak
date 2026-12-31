"""Build an emulator prototype of a relocatable GCBOOT Archive record."""

from __future__ import annotations

import hashlib
from pathlib import Path
import struct

from audit_launcher_registry import ROOT
from build import compile_payload
from build_gc_smartpad_ram_image import build as build_smartpad
from evop_home_evic import HOME_ASSET_SLOT, convert as convert_evic
from home_icon import from_png, hover_color_pair


DATA_SIZE = 3072
TITLE_OFFSET = 600
TICK_OFFSET = 700
PROVIDER_OFFSET = 1100
SMARTPAD_OFFSET = 1536
RUNNER_OFFSET = 3072
APP_INFO_OFFSET = 3824
APP_INFO_RAM = 0x20140660


def build(output_dir: Path, *, runner: bool = False,
          restore_15: bool = False,
          checkpoint_manifest: bytes | None = None,
          stub_gcfixc: bool = False,
          retire_gcfixb_prefix_fnv: int | None = None,
          retire_gcfixd_prefix_fnv: int | None = None,
          retire_gcfixe_prefix_fnv: int | None = None,
          selected_icon_png: Path | None = None,
          idle_icon_png: Path | None = None,
          runner_image: bytes | None = None,
          home18_guest: bool = False,
          home18_guest_icons: tuple[bytes, bytes] | None = None,
          home18_guest_titles: tuple[str, str] | None = None) -> tuple[bytes, bytes, dict]:
    output_dir.mkdir(parents=True, exist_ok=True)
    if (selected_icon_png is None) != (idle_icon_png is None):
        raise ValueError("provide both selected and idle icon PNGs")
    if restore_15 and not runner:
        raise ValueError("15-entry Home repair requires the runner layout")
    if runner_image is not None and not runner:
        raise ValueError("runner image requires the runner layout")
    if home18_guest and (not runner or not restore_15 or checkpoint_manifest is None or
                         runner_image is not None):
        raise ValueError("18-tile guest mode requires source-built checkpoint runner")
    asset_mode = home18_guest_icons is not None
    if asset_mode != (home18_guest_titles is not None) or (asset_mode and
            (not home18_guest or selected_icon_png is not None or
             len(home18_guest_icons) != 2 or len(home18_guest_titles) != 2)):
        raise ValueError("guest Home assets require two EVIC sources and two titles")
    title_bytes = ()
    home_assets = ()
    home_hovers = ()
    if asset_mode:
        title_bytes = tuple(title.encode("ascii") + b"\0"
                            for title in home18_guest_titles)
        if any(len(title) > 16 or len(title) < 2 or
               any(byte < 32 or byte > 126 for byte in title[:-1])
               for title in title_bytes):
            raise ValueError("guest Home titles must be 1..15 printable ASCII bytes")
        converted = tuple(convert_evic(source) for source in home18_guest_icons)
        home_assets = tuple(item[0] for item in converted)
        home_hovers = tuple(item[2] for item in converted)
    if checkpoint_manifest is not None and (
            not restore_15 or not runner or len(checkpoint_manifest) != 32):
        raise ValueError("boot checkpoint selector needs a 32-byte manifest and Home repair")
    if sum(value is not None for value in (retire_gcfixb_prefix_fnv,
                                           retire_gcfixd_prefix_fnv,
                                           retire_gcfixe_prefix_fnv)) > 1:
        raise ValueError("select only one old resident hook name")
    if (retire_gcfixb_prefix_fnv is not None or
            retire_gcfixd_prefix_fnv is not None or
            retire_gcfixe_prefix_fnv is not None) and not stub_gcfixc:
        raise ValueError("resident retirement requires the strict GCFIXC stub")
    hover = (home_hovers[0] if asset_mode else
             hover_color_pair(from_png(selected_icon_png), from_png(idle_icon_png))
             if selected_icon_png is not None else
             {"corner": 0x182d, "selected": 0x07ff, "idle": 0x035a,
              "palette_offset": 12, "changed_pixels": 1080})
    seed = (ROOT / "payload/archive_boot_record_seed.bin").read_bytes()
    if len(seed) != 156 or seed[112:116] != b"2TE#":
        raise RuntimeError("Archive boot seed changed")
    stub, _ = compile_payload(ROOT / "payload/archive_gc_stack_relocator.S",
                              output_dir / "stub",
                              ("EVO_GC_STUB_GCFIXC=1",) if stub_gcfixc else ())
    provider, _ = compile_payload(ROOT / "payload/archive_gc_icon_provider.S",
                                  output_dir / "provider",
                                  (("EVO_GC_RUNNER=1",) if runner else ()) +
                                  (("EVO_HOME18_GUEST=1",) if home18_guest else ()) +
                                  (("EVO_HOME18_ASSETS_GUEST=1",) if asset_mode else ()) +
                                  (f"EVO_HOVER_CORNER=0x{hover['corner']:04x}",
                                   f"EVO_HOVER_SELECTED=0x{hover['selected']:04x}",
                                   f"EVO_HOVER_IDLE=0x{hover['idle']:04x}",
                                   f"EVO_HOVER_PALETTE_OFFSET={hover['palette_offset']}") +
                                  ((f"EVO_HOVER_SECOND_CORNER=0x{home_hovers[1]['corner']:04x}",
                                    f"EVO_HOVER_SECOND_SELECTED=0x{home_hovers[1]['selected']:04x}",
                                    f"EVO_HOVER_SECOND_IDLE=0x{home_hovers[1]['idle']:04x}",
                                    f"EVO_HOVER_SECOND_PALETTE_OFFSET={home_hovers[1]['palette_offset']}")
                                   if asset_mode else ()))
    if len(provider) % 4 or len(provider) > (272 if home18_guest else 224):
        raise RuntimeError("GCBOOT RAM icon provider is too large")
    runner_code = b""
    if runner:
        if runner_image is None:
            runner_code, _ = compile_payload(ROOT / "payload/evo_program_runner.c",
                                             output_dir / "runner",
                                             ("EVO_HOME18_GUEST=1",) if home18_guest else ())
        else:
            runner_code = runner_image
        if len(runner_code) > 1024 or len(runner_code) % 4:
            raise RuntimeError("EVOP runner does not fit GCBOOT extension")
    app_info_offset = 3856 if home18_guest else APP_INFO_OFFSET
    selector = b""
    selector_offset = 4096
    selector_ram = 0x20170000
    if checkpoint_manifest is not None:
        words = struct.unpack("<8I", checkpoint_manifest)
        assignments = "\n".join(
            f"    expected_manifest[{at}] = 0x{value:08x}u;"
            for at, value in enumerate(words))
        source = output_dir / "boot-selector.c"
        source.write_text(
            (ROOT / "payload/archive_checkpoint_select.c.in").read_text(
                encoding="utf-8").replace("@MANIFEST_ASSIGNMENTS@", assignments),
            encoding="utf-8")
        selector, _ = compile_payload(source, output_dir / "selector")
        if len(selector) % 4 or len(selector) > 1024:
            raise RuntimeError("boot checkpoint selector exceeds its extension slot")
    title_offset, tick_offset, provider_offset = (
        ((10240 if asset_mode else 6128, 5120, 5856)
         if home18_guest else (6000, 5120, 5760))
        if checkpoint_manifest is not None else
        (720, 736 if restore_15 else 800,
         1360 if restore_15 else 1300) if runner else
        (TITLE_OFFSET, TICK_OFFSET, PROVIDER_OFFSET))
    tick, _ = compile_payload(ROOT / "payload/systick_home_tile.S",
                              output_dir / "tick",
                              ("EVO_HOME_ICON_PROVIDER_RAM=0x20140634",
                               "EVO_GC_REFRESH_INLINE=1") +
                              (("EVO_GC_RUNNER=1",) if runner else ()) +
                              (("EVO_HOME18_GUEST=1",) if home18_guest else ()) +
                              (("EVO_HOME18_ASSETS_GUEST=1",)
                               if asset_mode else ()) +
                              (("EVO_HOME_RESTORE_15=1",) if restore_15 else ()))
    if len(tick) % 4:
        raise RuntimeError("SysTick size is not word-aligned")
    hook, _ = compile_payload(ROOT / "payload/archive_gc_boot.S",
                              output_dir / "hook",
                              (f"EVO_GC_TICK_WORDS={len(tick) // 4}",
                               f"EVO_GC_PROVIDER_WORDS={len(provider) // 4}",
                               f"EVO_GC_TITLE_OFFSET={title_offset}",
                               f"EVO_GC_TICK_OFFSET={tick_offset}",
                               f"EVO_GC_PROVIDER_OFFSET={provider_offset}") +
                              ((f"EVO_GC_RUNNER_WORDS={len(runner_code) // 4}",)
                               if runner else ()) +
                              ((f"EVO_GC_APP_INFO_OFFSET={app_info_offset}",)
                               if home18_guest else ()) +
                              (("EVO_HOME18_GUEST=1",) if home18_guest else ()) +
                              (("EVO_HOME18_ASSETS_GUEST=1",) if asset_mode else ()) +
                              (("EVO_HOME_RESTORE_15=1",) if restore_15 else ()) +
                              ((f"EVO_GC_SELECTOR_WORDS={len(selector) // 4}",
                                f"EVO_GC_SELECTOR_OFFSET={selector_offset}",
                                f"EVO_GC_SELECTOR_RAM=0x{selector_ram:08x}")
                              if selector else ()) +
                              ((f"EVO_GC_RETIRE_OLD_PREFIX_FNV=0x{retire_gcfixb_prefix_fnv:08x}",)
                               if retire_gcfixb_prefix_fnv is not None else ()) +
                              ((f"EVO_GC_RETIRE_OLD_PREFIX_FNV=0x{retire_gcfixd_prefix_fnv:08x}",
                                "EVO_GC_RETIRE_OLD_GCFIXD=1")
                               if retire_gcfixd_prefix_fnv is not None else ()) +
                              ((f"EVO_GC_RETIRE_OLD_PREFIX_FNV=0x{retire_gcfixe_prefix_fnv:08x}",
                                "EVO_GC_RETIRE_OLD_GCFIXE=1")
                               if retire_gcfixe_prefix_fnv is not None else ()))
    smartpad, smartpad_manifest = build_smartpad(
        ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    data_size = 10272 if asset_mode else 6144 if selector else 4096 if runner else DATA_SIZE
    spans = [(32, 72, "stub"), (112, len(hook), "hook"),
             (title_offset, 16 if asset_mode else 9, "title"),
             (tick_offset, len(tick), "tick"),
             (provider_offset, len(provider), "provider"),
             (SMARTPAD_OFFSET, len(smartpad), "SmartPad")]
    if asset_mode:
        spans.extend(((6144, HOME_ASSET_SLOT, "first Home art"),
                      (8192, HOME_ASSET_SLOT, "second Home art"),
                      (10256, 16, "second Home title")))
    if runner:
        spans.extend(((RUNNER_OFFSET, len(runner_code), "runner"),
                      (app_info_offset, 204, "App info")))
    if selector:
        spans.append((selector_offset, len(selector), "selector"))
    spans.sort()
    if (len(stub) > 72 or any(start + size > end for
            (start, size, _), (end, _, _) in zip(spans, spans[1:])) or
            spans[-1][0] + spans[-1][1] > data_size):
        raise RuntimeError("GCBOOT code exceeds its record slots")
    data = bytearray(b"\xff" * data_size)
    data[:112] = seed[:112]
    data[20:28] = b"GCBOOT\0\0"
    data[32:104] = stub + b"\xff" * (72 - len(stub))
    struct.pack_into("<I", data, 104, 0x2009ABB9)
    data[112:112 + len(hook)] = hook
    if asset_mode:
        data[title_offset:title_offset + 16] = title_bytes[0].ljust(16, b"\0")
        data[10256:10272] = title_bytes[1].ljust(16, b"\0")
        for address, asset in ((6144, home_assets[0]), (8192, home_assets[1])):
            data[address:address + len(asset)] = asset
    else:
        data[title_offset:title_offset + 9] = b"EvoColor\0"
    data[tick_offset:tick_offset + len(tick)] = tick
    data[provider_offset:provider_offset + len(provider)] = provider
    if selector:
        data[selector_offset:selector_offset + len(selector)] = selector
    data[SMARTPAD_OFFSET:SMARTPAD_OFFSET + len(smartpad)] = smartpad
    if runner:
        data[RUNNER_OFFSET:RUNNER_OFFSET + len(runner_code)] = runner_code
        # App Management copies 196 bytes from the launcher's fifth callback.
        # The older EvoColor placeholder returned NULL, causing a SecureFault
        # and RAM reset in Memory Management/Delete... > Apps.
        info = bytearray(196)
        info[:9] = b"EvoColor\0"
        struct.pack_into("<I", info, 28, 0xA9C2)
        info[92:104] = b"7.1.0.4421\0\0"
        data[app_info_offset:app_info_offset + 8] = struct.pack(
            "<HHI", 0x4800, 0x4770, APP_INFO_RAM + 8)
        data[app_info_offset + 8:app_info_offset + 204] = info
    meta = bytearray(seed[112:])
    struct.pack_into("<I", meta, 16, data_size)
    struct.pack_into("<8H", meta, 28,
                     *(0xE800 + ord(char) - ord("A") for char in "GCBOOT"), 0, 0)
    manifest = {"name": "GCBOOT", "data_bytes": len(data),
                "header_bytes": len(meta), "stub_bytes": len(stub),
                "hook_bytes": len(hook), "tick_bytes": len(tick),
                "provider_bytes": len(provider),
                "restore_15": restore_15,
                "checkpoint_manifest_sha256": (checkpoint_manifest.hex()
                                               if checkpoint_manifest is not None else None),
                "selector_bytes": len(selector),
                "selector_ram": f"0x{selector_ram:08x}" if selector else None,
                "hover_colors": hover,
                "title_offset": title_offset, "tick_offset": tick_offset,
                "provider_offset": provider_offset,
                "runner_bytes": len(runner_code),
                "app_info_offset": app_info_offset if runner else None,
                "app_info_bytes": 196 if runner else 0,
                "smartpad_ram": smartpad_manifest,
                "data_sha256": hashlib.sha256(data).hexdigest(),
                "header_sha256": hashlib.sha256(meta).hexdigest(),
                "scope": "host-built emulator prototype; not a hardware installer"}
    if home18_guest:
        manifest["home18_guest"] = True
    if asset_mode:
        manifest["home18_evic_sha256"] = [hashlib.sha256(x).hexdigest()
                                           for x in home18_guest_icons]
        manifest["home18_art_sha256"] = [hashlib.sha256(x).hexdigest()
                                          for x in home_assets]
        manifest["home18_hover"] = home_hovers
        manifest["home18_titles"] = list(home18_guest_titles)
    return bytes(data), bytes(meta), manifest


if __name__ == "__main__":
    import argparse
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runner", action="store_true")
    parser.add_argument("--restore-15", action="store_true")
    parser.add_argument("--selected-icon-png", type=Path)
    parser.add_argument("--idle-icon-png", type=Path)
    parser.add_argument("--output-dir", type=Path,
                        default=ROOT / ".build/gc-boot-record-build")
    args = parser.parse_args()
    output = args.output_dir.resolve()
    try:
        data, header, manifest = build(
            output, runner=args.runner, restore_15=args.restore_15,
            selected_icon_png=args.selected_icon_png.resolve()
            if args.selected_icon_png else None,
            idle_icon_png=args.idle_icon_png.resolve()
            if args.idle_icon_png else None)
    except ValueError as exc:
        parser.error(str(exc))
    (output / "GCBOOT.data.bin").write_bytes(data)
    (output / "GCBOOT.header.bin").write_bytes(header)
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))
