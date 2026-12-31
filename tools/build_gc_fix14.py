"""Build guarded GCBOOT replacement stages for the exact post-GC 14-record layout.

The first four stages append GCFIXA data, the fifth retires the old GCBOOT,
and the last two program the header fields and then its magic word. Hardware
use requires fresh
read-only preflight and a separate guest-emulator installation trial.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import struct

from audit_launcher_registry import ROOT
from build_segmented_app_installer import fnv1a, make_stage
from validate_archive_wrap import run


FREE_HEADER = 0x00FC08E8
OLD_HEADER = 0x00FC1914
OLD_RECORD_FNV = 0xBC55A030
OLD_DATA_SHA256 = "a178875ff0dc9f838a7e5e50a8a13f71945a3a4ece13fdd281a393bdd64139a1"
REQUIRED_HEADERS = (
    (0x00FC3F98, 0x751E1795),  # APPIMG
    (0x00FC396C, 0xA71AE4EA),  # EVCAPP
    (0x00FC2940, 0x1C2BB585),  # ICOAPP
    (OLD_HEADER, 0x666D743F),  # existing GCBOOT
)


@dataclass(frozen=True)
class Layout:
    free_header: int
    old_header: int
    old_record_fnv: int
    required_headers: tuple[tuple[int, int], ...]
    lower_header: int | None = None
    old_name: str = "GCBOOT"
    old_data_sha256: str = OLD_DATA_SHA256
    new_name: str = "GCFIXA"
    restore_15: bool = False


ORIGINAL_LAYOUT = Layout(FREE_HEADER, OLD_HEADER, OLD_RECORD_FNV,
                         REQUIRED_HEADERS)


def retire_source(new_start: int, new_data_fingerprint: int,
                  layout: Layout = ORIGINAL_LAYOUT,
                  new_data_size: int = 4096,
                  extra_required_spans: tuple[tuple[int, int, int], ...] = (),
                  old_data_size: int = 4096,
                  staged_header_fingerprint: int | None = None) -> str:
    if staged_header_fingerprint is None:
        staged_header_fingerprint = fnv1a(b"\xff" * 44)
    extra_checks = "".join(
        f"    ldr r0,=0x{address:08x}\n"
        f"    ldr r1,={size}\n"
        "    bl fingerprint\n"
        f"    ldr r1,=0x{expected:08x}\n"
        "    cmp r2,r1\n"
        "    bne wrong_layout\n"
        for address, size, expected in extra_required_spans)
    header_checks = "".join(
        f"    ldr r0,=0x{address:08x}\n"
        "    movs r1,#44\n"
        "    bl fingerprint\n"
        f"    ldr r1,=0x{expected:08x}\n"
        "    cmp r2,r1\n"
        "    bne wrong_layout\n"
        for address, expected in layout.required_headers if address != layout.old_header)
    return f"""/* Retire the old {layout.old_name} after replacement data is staged. */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push {{r4,lr}}
    sub sp,#8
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
{header_checks}
    ldr r0,=0x{new_start:08x}
    ldr r1,={new_data_size}
    bl fingerprint
    ldr r1,=0x{new_data_fingerprint:08x}
    cmp r2,r1
    bne wrong_layout
    ldr r0,=0x{layout.free_header:08x}
    movs r1,#44
    bl fingerprint
    ldr r1,=0x{staged_header_fingerprint:08x}
    cmp r2,r1
    bne wrong_layout
    ldr r0,=0x{layout.old_header + 4:08x}
    ldr r1,[r0]
    uxtb r2,r1
    cmp r2,#0
    beq done_ok
    cmp r2,#255
    bne wrong_layout
    ldr r0,=0x{layout.old_header - old_data_size:08x}
    ldr r1,={old_data_size + 44}
    bl fingerprint
    ldr r1,=0x{layout.old_record_fnv:08x}
    cmp r2,r1
    bne wrong_layout
{extra_checks}
    cpsid i
    ldr r0,=0xe000ed08
    ldr r1,=0x00100400
    str r1,[r0]
    dsb
    isb
    cpsie i
    ldr r4,=0x001038a9
    ldr r0,=0x{layout.old_header + 4:08x}
    ldr r1,[r0]
    bic r1,r1,#255
    str r1,[sp]
    mov r1,sp
    movs r2,#4
    blx r4
    cbz r0,failed
    ldr r0,=0x{layout.old_header + 4:08x}
    ldrb r0,[r0]
    cbnz r0,failed
done_ok:
    movs r0,#85
    b done
fingerprint:
    ldr r2,=0x811c9dc5
    ldr r3,=0x01000193
fingerprint_next:
    ldrb r12,[r0],#1
    eor r2,r2,r12
    muls r2,r3
    subs r1,#1
    bne fingerprint_next
    bx lr
wrong_os:
    movs r0,#89
    b done
wrong_layout:
    movs r0,#93
    b done
failed:
    movs r0,#87
done:
    add sp,#8
    pop {{r4,pc}}
.ltorg
"""


def build(source_flash: Path, output: Path,
          layout: Layout = ORIGINAL_LAYOUT) -> dict:
    from build_gc_boot_record import build as build_record
    from probe_current_icon_gc import records
    from probe_gc_boot_app import active_payloads
    output.mkdir(parents=True, exist_ok=True)
    image = source_flash.resolve().read_bytes()
    prior = records(image)
    old = prior[layout.old_name]
    if (sum(active_payloads(image).values()) != 14 or
            old["header"] != layout.old_header or old["status"] != 255 or
            old["length"] != 4096 or
            hashlib.sha256(image[16 + old["data"]:16 + old["header"]]).hexdigest()
            != layout.old_data_sha256 or
            fnv1a(image[16 + old["data"]:16 + old["header"] + 44])
            != layout.old_record_fnv):
        raise RuntimeError("source does not match the validated post-GC layout")
    if layout.lower_header is None:
        if old["data"] - 44 != layout.free_header:
            raise RuntimeError("old record is not adjacent to free Archive")
    else:
        lower = prior["E?D?S"]
        if (lower["header"] != layout.lower_header or
                lower["length"] != 500 or lower["status"] != 255 or
                lower["data"] - 44 != layout.free_header or
                lower["header"] + 44 != old["data"]):
            raise RuntimeError("lower AppVar record is not in expected position")
    for address, fingerprint in layout.required_headers:
        if fnv1a(image[16 + address:16 + address + 44]) != fingerprint:
            raise RuntimeError(f"header {address:#x} differs from the fixture")
    data, header, record = build_record(output / "record-build", runner=True,
                                        restore_15=layout.restore_15)
    data = bytearray(data)
    meta = bytearray(header)
    if (len(layout.new_name) != 6 or not layout.new_name.isascii() or
            not layout.new_name.isalpha() or not layout.new_name.isupper()):
        raise ValueError("replacement name must be six uppercase letters")
    data[20:28] = layout.new_name.encode("ascii") + b"\0\0"
    struct.pack_into("<8H", meta, 28,
                     *(0xE800 + ord(char) - ord("A") for char in layout.new_name), 0, 0)
    data, meta = bytes(data), bytes(meta)
    start = layout.free_header - len(data)
    if image[16 + start:16 + layout.free_header + 44] != b"\xff" * (len(data) + 44):
        raise RuntimeError("replacement target span is not erased")
    required_spans = ((old["data"], 4140, layout.old_record_fnv),)
    stages = []
    for index in range(4):
        offset = index * 1024
        preflight = ((start, offset, fnv1a(data[:offset])) if offset else
                     (start, 4140, fnv1a(b"\xff" * 4140)))
        stages.append(make_stage(output, index, "data", start + offset,
                                 data[offset:offset + 1024],
                                 preflight=preflight,
                                 required_headers=layout.required_headers,
                                 required_spans=required_spans))
    source = output / "stage-04-retire.S"
    program = output / "stage-04-retire.py"
    source.write_text(retire_source(start, fnv1a(data), layout), encoding="utf-8")
    run(output / "stage-04-retire-build.txt", "python", str(ROOT / "tools/build.py"),
        str(source), "--output", str(program))
    stages.append({"index": 4, "label": "retire-old-gcboot",
                   "program": str(program),
                   "program_sha256": hashlib.sha256(program.read_bytes()).hexdigest()})
    retired_header = bytearray(image[16 + layout.old_header:16 + layout.old_header + 44])
    retired_header[4] = 0
    retired_record = bytearray(image[16 + old["data"]:16 + layout.old_header + 44])
    retired_record[4096 + 4] = 0
    stages.append(make_stage(output, 5, "header-tail", layout.free_header + 4, meta[4:],
                             preflight=(start, 4096, fnv1a(data)),
                             required_headers=tuple(
                                 (address, fnv1a(retired_header) if address == layout.old_header else fingerprint)
                                 for address, fingerprint in layout.required_headers),
                             required_spans=((old["data"], 4140,
                                              fnv1a(retired_record)),
                                             (layout.free_header, 44,
                                              fnv1a(b"\xff" * 44)))))
    staged_header = b"\xff" * 4 + meta[4:]
    stages.append(make_stage(output, 6, "header-magic", layout.free_header, meta[:4],
                             preflight=(start, 4140,
                                        fnv1a(data + staged_header)),
                             required_headers=tuple(
                                 (address, fnv1a(retired_header) if address == layout.old_header else fingerprint)
                                 for address, fingerprint in layout.required_headers),
                             required_spans=((old["data"], 4140,
                                              fnv1a(retired_record)),)))
    manifest = {"layout": f"ARCHIVE 42 0 14 {layout.free_header}",
                "old_name": layout.old_name,
                "new_name": layout.new_name,
                "restore_15": layout.restore_15,
                "old_record_vma": f"0x{layout.old_header:08x}",
                "old_record_fnv1a32": f"0x{layout.old_record_fnv:08x}",
                "new_data_vma": f"0x{start:08x}",
                "new_header_vma": f"0x{layout.free_header:08x}",
                "new_record_fnv1a32": f"0x{fnv1a(data + meta):08x}",
                "new_data_sha256": hashlib.sha256(data).hexdigest(),
                "new_header_sha256": hashlib.sha256(meta).hexdigest(),
                "stages": stages,
                "scope": "exact-layout emulator candidate; hardware not yet validated"}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_flash", type=Path)
    parser.add_argument("--output-dir", type=Path,
                        default=ROOT / ".build/gc-fix14-candidate")
    args = parser.parse_args()
    print(json.dumps(build(args.source_flash, args.output_dir), indent=2))
