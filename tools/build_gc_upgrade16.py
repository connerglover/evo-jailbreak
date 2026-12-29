"""Build guarded guest stages for a 16-record GCBOOT migration candidate.

The emitted Python programs are tied to the owner's reported OS and layout.
They remain emulator candidates until the full target span, header fingerprints,
guest writes, interrupted stages, and post-install GC are validated.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct

from audit_launcher_registry import ROOT
from build_gc_boot_record import build as build_record
from build_segmented_app_installer import fnv1a, make_stage
from validate_archive_wrap import run


LAYOUT = "ARCHIVE 42 0 16 16519824"
HEADER = 0x00FC1290
DATA_SIZE = 3072
REQUIRED_HEADERS = (
    (0x00FC3F98, 0x751E1795),  # APPIMG
    (0x00FC396C, 0x26FDB8D6),  # BOOTMARK
    (0x00FC3740, 0xA71AE4EA),  # EVCAPP
    (0x00FC2714, 0x0CA9053A),  # BOOTEVCA
    (0x00FC24E8, 0x1C2BB585),  # ICOAPP
    (0x00FC14BC, 0xD2519820),  # BOOTICON
)
OLD_BOOTS = (0x00FC396C, 0x00FC2714, 0x00FC14BC)


def retire_source(record_fingerprint: int, expected_status_words: tuple[int, ...],
                  start: int = HEADER - DATA_SIZE,
                  record_size: int = DATA_SIZE + 44) -> str:
    checks = []
    writes = []
    for index, (header, word) in enumerate(zip(OLD_BOOTS, expected_status_words)):
        checks.append(f"""
    ldr r0,=0x{header:08x}
    ldr r1,[r0]
    ldr r2,=0x23455432
    cmp r1,r2
    bne wrong_layout
    ldr r1,[r0,#16]
    cmp r1,#512
    bne wrong_layout
    ldr r1,[r0,#4]
    ldr r2,=0x{word & 0xffffff00:08x}
    bic r3,r1,#255
    cmp r3,r2
    bne wrong_layout
    uxtb r3,r1
    cmp r3,#0
    beq status_ok_{index}
    cmp r3,#255
    bne wrong_layout
status_ok_{index}:
""")
        writes.append(f"""
    ldr r0,=0x{header + 4:08x}
    ldr r1,[r0]
    uxtb r2,r1
    cbz r2,status_done_{index}
    bic r1,r1,#255
    str r1,[sp]
    mov r1,sp
    movs r2,#4
    blx r4
    cbz r0,failed
    ldr r0,=0x{header + 4:08x}
    ldr r1,[r0]
    ldr r2,=0x{word & 0xffffff00:08x}
    cmp r1,r2
    bne failed
status_done_{index}:
""")
    return f"""/* Retire three fixed-address hooks after GCBOOT is complete. */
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
    ldr r0,=0x{start:08x}
    ldr r1,={record_size}
    ldr r2,=0x811c9dc5
    ldr r3,=0x01000193
fingerprint_next:
    ldrb r12,[r0],#1
    eor r2,r2,r12
    muls r2,r3
    subs r1,#1
    bne fingerprint_next
    ldr r1,=0x{record_fingerprint:08x}
    cmp r2,r1
    bne wrong_layout
{''.join(checks)}
    /* The Python app must stop using our current Archive SysTick before
     * programming any of the old hook status words. */
    cpsid i
    ldr r0,=0xe000ed08
    ldr r1,=0x00100400
    str r1,[r0]
    dsb
    isb
    cpsie i
    ldr r4,=0x001038a9
{''.join(writes)}
    movs r0,#85
    b done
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


def build(output: Path, *, runner: bool = False) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    data, meta, record = build_record(output / "record-build", runner=runner)
    size = 4096 if runner else DATA_SIZE
    if len(data) != size or len(meta) != 44:
        raise RuntimeError("GCBOOT record size changed")
    start = HEADER - size
    stages = []
    for index, offset in enumerate(range(0, size, 1024)):
        preflight = ((start, offset, fnv1a(data[:offset])) if offset else None)
        stages.append(make_stage(output, index, "data", start + offset,
                                 data[offset:offset + 1024],
                                 preflight=preflight,
                                 required_headers=REQUIRED_HEADERS))
    header_index = size // 1024
    stages.append(make_stage(output, header_index, "header", HEADER, meta,
                             preflight=(start, size, fnv1a(data)),
                             required_headers=REQUIRED_HEADERS))
    # The retirement is a separate, resumable step after the new boot header.
    source = output / f"stage-{header_index + 1:02d}-retire.S"
    program = output / f"stage-{header_index + 1:02d}-retire.py"
    source_fixture = ROOT / ".build/stacked-original-app-ptty5jpt/working.flash"
    if not source_fixture.is_file():
        raise RuntimeError("verified 16-record emulator fixture is unavailable")
    image = source_fixture.read_bytes()
    words = tuple(struct.unpack_from("<I", image, 16 + address + 4)[0]
                  for address in OLD_BOOTS)
    if any(word & 255 != 255 for word in words):
        raise RuntimeError("the fixture's old boot records are not active")
    source.write_text(retire_source(fnv1a(data + meta), words,
                                    start, size + 44), encoding="utf-8")
    run(output / f"stage-{header_index + 1:02d}-retire-build.txt", "python", str(ROOT / "tools/build.py"),
        str(source), "--output", str(program))
    stages.append({"index": header_index + 1, "label": "retire-old-hooks",
                   "program": str(program),
                   "program_sha256": hashlib.sha256(program.read_bytes()).hexdigest(),
                   "status_vmas": [f"0x{address + 4:08x}" for address in OLD_BOOTS]})
    manifest = {"diagnostic_line": LAYOUT, "record": record,
                "record_start_vma": f"0x{start:08x}",
                "record_header_vma": f"0x{HEADER:08x}",
                "required_header_fingerprints": [
                    {"address": f"0x{address:08x}", "fnv1a32": f"0x{value:08x}"}
                    for address, value in REQUIRED_HEADERS],
                "stages": stages,
                "scope": "guarded 16-record emulator migration candidate; no hardware use",
                "runner": runner}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n",
                                                 encoding="utf-8")
    return manifest


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path,
                        default=ROOT / ".build/gc-upgrade16-candidate")
    parser.add_argument("--runner", action="store_true",
                        help="include the experimental EVOP program runner")
    args = parser.parse_args()
    print(json.dumps(build(args.output_dir.resolve(), runner=args.runner), indent=2))
