"""Build staged Archive writes for an original unsigned App larger than one loader.

Each generated Python program carries one bounded Archive write. Run them in
manifest order on the pinned OS; a cold boot sees the App only after the final
boot-record stage. A stage can resume after an exact word-aligned prefix if
its remaining bytes are erased. These are layout-specific emulator candidates,
not a hardware-validated installer.

The stock SmartPad/EasyData hub option is a failing research candidate: its
EasyData callback is reached, but the EasyData UI does not open.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile

from audit_launcher_registry import ROOT, audit
from build import compile_payload
from validate_archive_wrap import run


STAGE_TEMPLATE = """/* One layout-specific Archive write. OS 7.1.0.4421 only. */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push {r4,lr}
    ldr r0,=0x00382504
    ldr r1,[r0]
    ldr r2,=0xf0002500
    cmp r1,r2
    bne wrong_os
    ldr r0,=0x00384a5c
    ldr r1,[r0]
    ldr r2,=0xb08db5f0
    cmp r1,r2
    bne wrong_os
    ldr r0,=0x003af12c
    ldr r1,[r0]
    ldr r2,=0x8010f8d0
    cmp r1,r2
    bne wrong_os
    ldr r0,=0x00674350
    ldr r1,[r0]
    ldr r2,=0x96f3b83d
    cmp r1,r2
    bne wrong_os
@PREFLIGHT@
    /* A completed stage is a no-op. Resume only after a whole-word prefix
     * matches and every remaining word is erased; refuse damaged words. */
    ldr r0,=@TARGET@
    adr r1,payload
    ldr r2,=@SIZE@
same_next:
    ldr r3,[r0]
    ldr r12,[r1]
    cmp r3,r12
    bne check_erased
    adds r0,#4
    adds r1,#4
    subs r2,#4
    bne same_next
    movs r0,#85
    pop {r4,pc}
check_erased:
    push {r0-r3}
    ldr r3,=0xffffffff
check_next:
    ldr r12,[r0],#4
    cmp r12,r3
    bne partial_occupied
    subs r2,#4
    bne check_next
    pop {r0-r3}
    ldr r4,=0x001038a9
    blx r4
    cbz r0,failed
    /* Report success only after the exact payload is visible in flash. */
    ldr r0,=@TARGET@
    adr r1,payload
    ldr r2,=@SIZE@
verify_next:
    ldr r3,[r0],#4
    ldr r12,[r1],#4
    cmp r3,r12
    bne failed
    subs r2,#4
    bne verify_next
    movs r0,#85
    pop {r4,pc}
wrong_os:
    movs r0,#89
    pop {r4,pc}
wrong_layout:
    movs r0,#93
    pop {r4,pc}
occupied:
    movs r0,#91
    pop {r4,pc}
partial_occupied:
    add sp,#16
    b occupied
failed:
    movs r0,#87
    pop {r4,pc}
.ltorg
.align 2
payload:
@BYTES@
"""


def fnv1a(data: bytes) -> int:
    value = 0x811C9DC5
    for byte in data:
        value = ((value ^ byte) * 0x01000193) & 0xFFFFFFFF
    return value


def encoded(raw: bytes) -> str:
    return "\n".join("    .byte " + ",".join(f"0x{x:02x}" for x in raw[i:i + 16])
                     for i in range(0, len(raw), 16))


def make_stage(output_dir: Path, index: int, label: str, target: int,
               contents: bytes, *, preflight: tuple[int, int, int] | None = None,
               required_headers: tuple[tuple[int, int], ...] = (),
               required_spans: tuple[tuple[int, int, int], ...] = (),
               completed_preflight: tuple[int, int, int] | None = None,
               compact_header_loop: bool = False) -> dict:
    if not contents or target % 4 or len(contents) % 4:
        raise ValueError("staged Archive writes must be nonempty and four-byte aligned")
    source = output_dir / f"stage-{index:02d}-{label}.S"
    program = output_dir / f"stage-{index:02d}-{label}.py"
    assembly = STAGE_TEMPLATE
    preflight_code = ""
    if compact_header_loop and required_headers:
        if len({address for address, _ in required_headers}) != len(required_headers):
            raise ValueError("compact header table contains duplicate addresses")
        preflight_code += ("    adr r4,header_fingerprints\n"
                           "header_fingerprint_next:\n"
                           "    adr r0,header_fingerprints_end\n"
                           "    cmp r4,r0\n"
                           "    beq header_fingerprints_done\n"
                           "    ldr r0,[r4],#4\n"
                           "    ldr r1,[r4],#4\n"
                           "    push {r1}\n"
                           "    movs r1,#44\n"
                           "    ldr r2,=0x811c9dc5\n"
                           "    ldr r3,=0x01000193\n"
                           "header_fingerprint_bytes:\n"
                           "    ldrb r12,[r0],#1\n"
                           "    eor r2,r2,r12\n"
                           "    muls r2,r3\n"
                           "    subs r1,#1\n"
                           "    bne header_fingerprint_bytes\n"
                           "    pop {r1}\n"
                           "    cmp r2,r1\n"
                           "    bne wrong_layout\n"
                           "    b header_fingerprint_next\n"
                           "    .align 2\n"
                           "header_fingerprints:\n" +
                           "".join(f"    .word 0x{address:08x},0x{fingerprint:08x}\n"
                                   for address, fingerprint in required_headers) +
                           "header_fingerprints_end:\n"
                           "header_fingerprints_done:\n")
    for header_index, (address, fingerprint) in enumerate(
            () if compact_header_loop else required_headers):
        preflight_code += (f"    ldr r0,=0x{address:08x}\n"
                           "    movs r1,#44\n"
                           "    ldr r2,=0x811c9dc5\n"
                           "    ldr r3,=0x01000193\n"
                           f"fingerprint_header_{header_index}:\n"
                           "    ldrb r12,[r0],#1\n"
                           "    eor r2,r2,r12\n"
                           "    muls r2,r3\n"
                           "    subs r1,#1\n"
                           f"    bne fingerprint_header_{header_index}\n"
                           f"    ldr r1,=0x{fingerprint:08x}\n"
                           "    cmp r2,r1\n"
                           "    bne wrong_layout\n")
    for span_index, (address, size, fingerprint) in enumerate(required_spans):
        preflight_code += (f"    ldr r0,=0x{address:08x}\n"
                           f"    ldr r1,={size}\n"
                           "    ldr r2,=0x811c9dc5\n"
                           "    ldr r3,=0x01000193\n"
                           f"fingerprint_span_{span_index}:\n"
                           "    ldrb r12,[r0],#1\n"
                           "    eor r2,r2,r12\n"
                           "    muls r2,r3\n"
                           "    subs r1,#1\n"
                           f"    bne fingerprint_span_{span_index}\n"
                           f"    ldr r1,=0x{fingerprint:08x}\n"
                           "    cmp r2,r1\n"
                           "    bne wrong_layout\n")
    if completed_preflight:
        address, size, fingerprint = completed_preflight
        preflight_code += (f"    ldr r0,=0x{address:08x}\n"
                           f"    ldr r1,={size}\n"
                           "    ldr r2,=0x811c9dc5\n"
                           "    ldr r3,=0x01000193\n"
                           "fingerprint_completed:\n"
                           "    ldrb r12,[r0],#1\n"
                           "    eor r2,r2,r12\n"
                           "    muls r2,r3\n"
                           "    subs r1,#1\n"
                           "    bne fingerprint_completed\n"
                           f"    ldr r1,=0x{fingerprint:08x}\n"
                           "    cmp r2,r1\n"
                           "    bne stage_incomplete\n"
                           "    movs r0,#85\n"
                           "    pop {r4,pc}\n"
                           "stage_incomplete:\n")
    if preflight:
        check_start, check_size, check_hash = preflight
        preflight_code += (f"    ldr r0,=0x{check_start:08x}\n"
                          f"    ldr r1,={check_size}\n"
                          "    ldr r2,=0x811c9dc5\n"
                          "    ldr r3,=0x01000193\n"
                          "fingerprint_next:\n"
                          "    ldrb r12,[r0],#1\n"
                          "    eor r2,r2,r12\n"
                          "    muls r2,r3\n"
                          "    subs r1,#1\n"
                          "    bne fingerprint_next\n"
                          f"    ldr r1,=0x{check_hash:08x}\n"
                          "    cmp r2,r1\n"
                          "    bne wrong_layout")
    assembly = assembly.replace("@PREFLIGHT@", preflight_code)
    for key, replacement in (("@TARGET@", f"0x{target:08x}"),
                             ("@SIZE@", str(len(contents))),
                             ("@BYTES@", encoded(contents))):
        if assembly.count(key) == 0:
            raise RuntimeError(f"stage placeholder missing: {key}")
        assembly = assembly.replace(key, replacement)
    source.write_text(assembly, encoding="utf-8")
    run(output_dir / f"stage-{index:02d}-{label}-build.txt", sys.executable,
        str(ROOT / "tools/build.py"), str(source), "--output", str(program))
    return {"index": index, "label": label, "target_vma": f"0x{target:08x}",
            "bytes": len(contents), "content_sha256": hashlib.sha256(contents).hexdigest(),
            "program": str(program),
            "program_sha256": hashlib.sha256(program.read_bytes()).hexdigest()}


def build_segmented(line: str, bundle: Path, output_dir: Path, *, source: Path | None,
                    name: str, holder_size: int, min_body_size: int,
                    chunk_size: int = 8192, pad_byte: int = 0xFF,
                    stock_easydata: bool = False,
                    stock_smartpad_easydata_hub: bool = False,
                    stock_smartpad_easydata_tiles: bool = False,
                    stacked_existing_smartpad: bool = False,
                    stacked_original_with_smartpad: bool = False,
                    stacked_icon_upgrade: bool = False,
                    icon_png: Path | None = None,
                    example_custom_icon: bool = False) -> dict:
    from build_layout_app_installer import (BOOT_SEED_SHA256, HOLDER_SEED_SHA256,
                                             checked_seed, parse_layout)
    from build_unsigned_app_image import build_image
    from home_icon import example_icon, from_png
    from relocate_stock_easydata import build_image as relocate_easydata
    from relocate_stock_smartpad import build_image as relocate_smartpad
    count, header = parse_layout(line)
    audit(bundle)
    if sum((stacked_existing_smartpad, stacked_original_with_smartpad,
            stacked_icon_upgrade)) > 1:
        raise ValueError("choose one stacked variant")
    if icon_png is not None and example_custom_icon:
        raise ValueError("choose a PNG or the example icon")
    if stacked_existing_smartpad and (
            not stock_smartpad_easydata_tiles or
            line.strip() != "ARCHIVE 42 0 12 16529216"):
        raise ValueError("stacked SmartPad trial requires the exact post-install layout")
    if stacked_original_with_smartpad and (
            line.strip() != "ARCHIVE 42 0 12 16529216" or
            stock_easydata or stock_smartpad_easydata_hub or
            stock_smartpad_easydata_tiles):
        raise ValueError("stacked original App trial requires the exact post-install layout")
    if stacked_icon_upgrade and (
            line.strip() != "ARCHIVE 42 0 14 16524520" or
            stock_easydata or stock_smartpad_easydata_hub or
            stock_smartpad_easydata_tiles or
            (icon_png is None and not example_custom_icon)):
        raise ValueError("icon upgrade requires the exact fourteen-record layout and an icon")
    if (holder_size < 1536 or holder_size > 512 * 1024 or holder_size % 4 or
            chunk_size < 512 or chunk_size > 16 * 1024 or chunk_size % 4):
        raise ValueError("holder must be 1536..524288 bytes; chunk 512..16384; both four-byte aligned")
    holder_seed = checked_seed(ROOT / "payload/archive_app_holder_seed.bin",
                               HOLDER_SEED_SHA256)
    boot_seed = checked_seed(ROOT / "payload/archive_boot_record_seed.bin",
                             BOOT_SEED_SHA256)
    if (len(holder_seed) != 1580 or len(boot_seed) != 156 or
            holder_seed[1536:1540] != b"2TE#" or
            struct.unpack_from("<I", holder_seed, 1552)[0] != 1536 or
            holder_seed[20:27] != b"APPIMG\0" or
            boot_seed[112:116] != b"2TE#"):
        raise RuntimeError("guest-derived Archive seed structure changed")
    holder_start = header - holder_size
    boot_header = holder_start - 44
    boot_start = boot_header - 512
    if boot_start < 0x680000:
        raise ValueError("not enough Archive address space for staged holder and hook")
    image_vma = holder_start + 128
    output_dir.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="segmented-app-build-", dir=ROOT / ".build"))
    child_images = []
    replacement_record_vma = None
    if stock_smartpad_easydata_tiles:
        if source is not None or stock_easydata or stock_smartpad_easydata_hub:
            raise ValueError("choose only the two-tile SmartPad/EasyData variant")
        image, image_manifest = relocate_smartpad(bundle, image_vma, app_id=0xB8)
        easydata_offset = 1536
        easydata, easydata_manifest = relocate_easydata(
            bundle, holder_start + easydata_offset)
        if easydata_offset + len(easydata) > holder_size:
            raise ValueError("EasyData does not fit the selected holder")
        child_images = [(easydata_offset, easydata, easydata_manifest)]
        replacement_record_vma = image_vma + 0x40
        record_vma = int(easydata_manifest["record_vma"], 16)
        title = "EasyData"
        app_source = "relocated_stock_smartpad_easydata_tiles"
    elif stock_smartpad_easydata_hub:
        if source is not None or stock_easydata:
            raise ValueError("the stock SmartPad and EasyData hub cannot use another App source")
        smartpad_offset, easydata_offset = 1536, 3072
        smartpad, smartpad_manifest = relocate_smartpad(
            bundle, holder_start + smartpad_offset)
        easydata, easydata_manifest = relocate_easydata(
            bundle, holder_start + easydata_offset)
        if smartpad_offset + len(smartpad) > easydata_offset or \
                easydata_offset + len(easydata) > holder_size:
            raise ValueError("stock SmartPad and EasyData do not fit the selected holder")
        hub_template = (ROOT / "payload/evo_app_hub.c.in").read_text(encoding="utf-8")
        hub_source = scratch / "evo_smartpad_easydata_hub.c"
        hub_source.write_text(
            hub_template.replace("@CHILD1_CALLBACK@", smartpad_manifest["callback_vma"])
                        .replace("@CHILD2_CALLBACK@", easydata_manifest["callback_vma"]),
            encoding="utf-8")
        image, image_manifest = build_image(hub_source, scratch / "hub", image_vma,
                                            name="EvoHub", app_id=0xBA)
        child_images = [(smartpad_offset, smartpad, smartpad_manifest),
                        (easydata_offset, easydata, easydata_manifest)]
        title = "EvoHub"
        app_source = "relocated_stock_smartpad_easydata_hub"
    elif stock_easydata:
        if source is not None:
            raise ValueError("choose either original native source or stock EasyData")
        image, image_manifest = relocate_easydata(bundle, image_vma)
        title = "EasyData"
        app_source = "relocated_stock_easydata"
    else:
        native_source = (source or ROOT / "payload/evo_color_app.c").resolve()
        image, image_manifest = build_image(native_source, scratch / "app", image_vma,
                                            name=name, min_body_size=min_body_size,
                                            pad_byte=pad_byte)
        title = name
        app_source = str(native_source)
        if stacked_original_with_smartpad or stacked_icon_upgrade:
            # Existing relocated SmartPad record from the corrected physical
            # layout. The new hook keeps that unsigned image in launcher slot 8.
            replacement_record_vma = 0x00FC3A58
    title_bytes = title.encode("ascii") + b"\0"
    if (len(title_bytes) > 64 or 128 + len(image) > holder_size or
            (child_images and 128 + len(image) > child_images[0][0]) or
            image_manifest["signature_tlv_present"] or
            any(child_manifest["signature_tlv_present"]
                for _, _, child_manifest in child_images)):
        raise ValueError("App image, title, or signature state is invalid for the holder")
    holder_data = bytearray(holder_seed[:1536] + b"\xff" * (holder_size - 1536))
    struct.pack_into("<I", holder_data, 12, holder_size - 8)
    holder_data[128:128 + len(image)] = image
    icon_bytes = (from_png(icon_png) if icon_png is not None else
                  example_icon() if example_custom_icon else None)
    icon_offset = max(2048, (128 + len(image) + 255) & ~255)
    icon_provider_offset = 320
    if icon_bytes is not None:
        if (len(title_bytes) > icon_provider_offset - 288 or
                icon_offset < 128 + len(image) or
                icon_offset + len(icon_bytes) > holder_size or child_images):
            raise ValueError("custom icon does not fit this App holder")
        holder_data[icon_offset:icon_offset + len(icon_bytes)] = icon_bytes
    for offset, child, _ in child_images:
        holder_data[offset:offset + len(child)] = child
    holder_meta = bytearray(holder_seed[1536:])
    struct.pack_into("<I", holder_meta, 16, holder_size)
    if stacked_existing_smartpad or stacked_original_with_smartpad or stacked_icon_upgrade:
        # Both the data name and tokenized Archive-header name must differ
        # from the current APPIMG / BOOTMARK records. Otherwise the old hook's
        # iterator stops at the first duplicate and never reaches this hook.
        holder_name = ("DUOIMG" if stacked_existing_smartpad else
                       "ICOAPP" if stacked_icon_upgrade else "EVCAPP")
        holder_data[20:26] = holder_name.encode("ascii")
        struct.pack_into("<6H", holder_meta, 28,
                         *(0xE800 + ord(char) - ord("A") for char in holder_name))

    if not stock_smartpad_easydata_tiles:
        record_vma = image_vma + 0x40
    hook_defines = (f"EVO_UNSIGNED_APP_RECORD=0x{record_vma:08x}",
                    f"EVO_HOME_TITLE_VMA=0x{boot_start + 288:08x}",
                    f"EVO_HOME_TICK_VMA=0x{(boot_start + 352) | 1:08x}",
                    f"EVO_ARCHIVE_BOOT_HEADER=0x{boot_header:08x}",
                    f"EVO_ARCHIVE_RECORDS_ABOVE={count + 1}",
                    "EVO_ARCHIVE_CONTINUE=1")
    if replacement_record_vma is not None:
        hook_defines += (f"EVO_REPLACE_SMARTPAD_RECORD=0x{replacement_record_vma:08x}",)
    hook, hook_disassembly = compile_payload(
        ROOT / "payload/archive_boot_home_tile.S", scratch / "hook",
        hook_defines)
    tick_defines = (() if icon_bytes is None else
                    (f"EVO_HOME_ICON_PROVIDER=0x{(boot_start + icon_provider_offset) | 1:08x}",))
    tick, tick_disassembly = compile_payload(
        ROOT / "payload/systick_home_tile.S", scratch / "tick", tick_defines)
    if len(hook) > 176 or len(tick) > 160:
        raise RuntimeError("boot hook or tick code exceeds the Archive record")
    (scratch / "hook-disassembly.txt").write_text(hook_disassembly, encoding="utf-8")
    (scratch / "tick-disassembly.txt").write_text(tick_disassembly, encoding="utf-8")
    boot_data = bytearray(b"\xff" * 512)
    boot_data[:112] = boot_seed[:112]
    if stacked_existing_smartpad or stacked_original_with_smartpad or stacked_icon_upgrade:
        boot_name = ("BOOTDUOA" if stacked_existing_smartpad else
                     "BOOTICON" if stacked_icon_upgrade else "BOOTEVCA")
        boot_data[20:28] = boot_name.encode("ascii")
    struct.pack_into("<I", boot_data, 104, (boot_start + 112) | 1)
    boot_data[112:112 + len(hook)] = hook
    boot_data[288:288 + len(title_bytes)] = title_bytes
    if icon_bytes is not None:
        provider, provider_disassembly = compile_payload(
            ROOT / "payload/home_icon_provider.S", scratch / "icon-provider",
            (f"EVO_HOME_ICON_ASSET=0x{holder_start + icon_offset:08x}",))
        if len(provider) > 352 - icon_provider_offset:
            raise RuntimeError("Home icon provider exceeds boot record slot")
        boot_data[icon_provider_offset:icon_provider_offset + len(provider)] = provider
        (scratch / "icon-provider-disassembly.txt").write_text(
            provider_disassembly, encoding="utf-8")
    boot_data[352:352 + len(tick)] = tick
    boot_meta = bytearray(boot_seed[112:])
    struct.pack_into("<I", boot_meta, 16, 512)
    if stacked_existing_smartpad or stacked_original_with_smartpad or stacked_icon_upgrade:
        struct.pack_into("<8H", boot_meta, 28,
                         *(0xE800 + ord(char) - ord("A") for char in boot_name))

    stages = []
    required_headers = (((0x00FC3F98, 0x751E1795),
                         (0x00FC396C, 0x26FDB8D6))
                        if stacked_original_with_smartpad else
                        ((0x00FC3F98, 0x751E1795),
                         (0x00FC396C, 0x26FDB8D6),
                         (0x00FC3740, 0xA71AE4EA),
                         (0x00FC2714, 0x0CA9053A))
                        if stacked_icon_upgrade else ())
    for offset in range(0, holder_size, chunk_size):
        contents = bytes(holder_data[offset:offset + chunk_size])
        stages.append(make_stage(output_dir, len(stages), "data",
                                 holder_start + offset, contents,
                                 required_headers=required_headers))
    stages.append(make_stage(output_dir, len(stages), "holder-header",
                             header, bytes(holder_meta),
                             required_headers=required_headers))
    holder_fingerprint = fnv1a(bytes(holder_data + holder_meta))
    stages.append(make_stage(output_dir, len(stages), "boot-record",
                             boot_start, bytes(boot_data + boot_meta),
                             preflight=(holder_start, holder_size + 44,
                                        holder_fingerprint),
                             required_headers=required_headers))
    manifest = {"diagnostic_line": line.strip(), "preexisting_headers": count,
                "holder_size": holder_size, "chunk_size": chunk_size,
                "pad_byte": pad_byte,
                "boot_preflight_holder_fnv1a": f"0x{holder_fingerprint:08x}",
                "required_header_fingerprints": [
                    {"address": f"0x{address:08x}", "fnv1a32": f"0x{fingerprint:08x}"}
                    for address, fingerprint in required_headers],
                "holder_start_vma": f"0x{holder_start:08x}",
                "boot_start_vma": f"0x{boot_start:08x}",
                "app_record_vma": f"0x{record_vma:08x}",
                "replaced_smartpad_record_vma":
                (f"0x{replacement_record_vma:08x}"
                 if replacement_record_vma is not None else None),
                "image": image_manifest, "image_sha256": hashlib.sha256(image).hexdigest(),
                "custom_icon": ({"asset_vma": f"0x{holder_start + icon_offset:08x}",
                                 "provider_vma": f"0x{(boot_start + icon_provider_offset) | 1:08x}",
                                 "asset_sha256": hashlib.sha256(icon_bytes).hexdigest(),
                                 "asset_bytes": len(icon_bytes)}
                                if icon_bytes is not None else None),
                "app_source": app_source,
                "stacked_existing_smartpad": stacked_existing_smartpad,
                "stacked_original_with_smartpad": stacked_original_with_smartpad,
                "stacked_icon_upgrade": stacked_icon_upgrade,
                "child_images": [{**child_manifest,
                                  "holder_offset": offset,
                                  "image_sha256": hashlib.sha256(child).hexdigest()}
                                 for offset, child, child_manifest in child_images],
                "stages": stages, "scratch_dir": str(scratch),
                "scope": ("experimental stacked SmartPad migration; emulator validation required"
                          if stacked_existing_smartpad else
                          "fourteen-record icon upgrade; emulator validation required"
                          if stacked_icon_upgrade else
                          "experimental original App beside installed SmartPad; emulator validation required"
                          if stacked_original_with_smartpad else
                          "experimental failing SmartPad/EasyData hub; emulator only"
                          if stock_smartpad_easydata_hub else
                          "experimental two-tile SmartPad/EasyData layout; emulator validation required"
                          if stock_smartpad_easydata_tiles else
                          "layout-specific staged emulator candidate; hardware not validated")}
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n",
                                               encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layout", required=True)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--stock-easydata", action="store_true")
    parser.add_argument("--stock-smartpad-easydata-hub", action="store_true",
                        help="research only: stage a duo whose EasyData callback does not open its UI")
    parser.add_argument("--stock-smartpad-easydata-tiles", action="store_true",
                        help="research only: register separate unsigned SmartPad and EasyData tiles")
    parser.add_argument("--stacked-existing-smartpad", action="store_true",
                        help="research only: use unique Archive names below the installed SmartPad")
    parser.add_argument("--stacked-original-with-smartpad", action="store_true",
                        help="research only: add an original App beside the installed SmartPad")
    parser.add_argument("--stacked-icon-upgrade", action="store_true",
                        help="research only: add custom-icon EvoColor below the installed Apps")
    parser.add_argument("--name", default="EvoColor")
    parser.add_argument("--holder-size", type=int, required=True)
    parser.add_argument("--min-body-size", type=int, default=1024)
    parser.add_argument("--chunk-size", type=int, default=8192)
    parser.add_argument("--pad-byte", type=lambda value: int(value, 0), default=0xFF)
    parser.add_argument("--icon-png", type=Path,
                        help="64x64 PNG with at most 256 RGB565 colors")
    parser.add_argument("--example-custom-icon", action="store_true",
                        help="use an original cyan diamond icon")
    parser.add_argument("--bundle", type=Path,
                        default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build_segmented(args.layout, args.bundle.resolve(),
                                     args.output_dir.resolve(), source=args.source,
                                     name=args.name, holder_size=args.holder_size,
                                     min_body_size=args.min_body_size,
                                     chunk_size=args.chunk_size,
                                     pad_byte=args.pad_byte,
                                     stock_easydata=args.stock_easydata,
                                     stock_smartpad_easydata_hub=
                                     args.stock_smartpad_easydata_hub,
                                     stock_smartpad_easydata_tiles=
                                     args.stock_smartpad_easydata_tiles,
                                     stacked_existing_smartpad=
                                     args.stacked_existing_smartpad,
                                     stacked_original_with_smartpad=
                                     args.stacked_original_with_smartpad,
                                     stacked_icon_upgrade=args.stacked_icon_upgrade,
                                     icon_png=args.icon_png,
                                     example_custom_icon=args.example_custom_icon), indent=2))


if __name__ == "__main__":
    main()
