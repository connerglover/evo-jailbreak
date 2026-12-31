"""Build a guarded GCFIXC replacement with prompt and EVOP Home queue.

This is an emulator-only candidate tied to one pinned E/C Archive layout.
No transfer or physical USB is performed by this builder.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import subprocess

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build import compile_payload
from build_gc_fix14 import Layout, retire_source
from build_segmented_app_installer import fnv1a, make_stage
from validate_archive_wrap import run


SOURCE = ROOT / ".build/v7-E-reset-status-h814d3_h/fresh-marker.flash"
SOURCE_SHA256 = "e40fd609ac71a5ec647d2891e7d2032f8036b496cc4908831a14dd6acab8e799"
OLD_DATA_SHA256 = "bfc9624bc997d9a5e4c32fcc44a8c7ea72968eb91b069c3b40513fd5a0a913ba"
TICK_DEFINES = ("EVO_HOME_ICON_PROVIDER_RAM=0x20140634",
                "EVO_GC_REFRESH_INLINE=1", "EVO_GC_RUNNER=1",
                "EVO_HOME_RESTORE_15=1")
EXTENDED_LENGTH = 7168


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def build(output: Path, *, carrier_length: int = 1340) -> dict:
    if not 1024 <= carrier_length <= 8192 or carrier_length % 4:
        raise ValueError("guest EVCOMP record length must be aligned and 1024..8192")
    if output.exists():
        raise RuntimeError("output exists; use a fresh disposable directory")
    source = SOURCE.read_bytes()
    if digest(source) != SOURCE_SHA256:
        raise RuntimeError("pinned one-use source flash differs")
    active = {item.name: item for item in entries(source)
              if item.status == 255 and item.name in ("GCFIXC", "EVRST", "EVCKPA")}
    if set(active) != {"GCFIXC", "EVRST", "EVCKPA"}:
        raise RuntimeError("one active old hook, marker, and checkpoint required")
    old, marker = active["GCFIXC"], active["EVRST"]
    if (old.length != 6144 or marker.length != 56 or
            marker.data - 44 != 0x00FAA268 or
            old.data - 44 != marker.header or
            source[16 + marker.data:16 + marker.header].count(b"# EVRST reset once 1") != 1):
        raise RuntimeError("GCFIXC/EVRST adjacency or active marker changed")
    old_data = source[16 + old.data:16 + old.header]
    old_header = source[16 + old.header:16 + old.header + 44]
    if digest(old_data) != OLD_DATA_SHA256 or old_data[0x234:0x236] != b"\x9b\x22":
        raise RuntimeError("old source hook or tick copy count differs")
    free_header = marker.data - 44
    new_start = free_header - EXTENDED_LENGTH
    if source[16 + new_start:16 + free_header + 44] != \
            b"\xff" * (EXTENDED_LENGTH + 44):
        raise RuntimeError("new Archive target is not fully erased")
    output.mkdir(parents=True)
    tick_source = output / "systick-prompt.S"
    # Other guest experiments may edit this shared source concurrently. Pin
    # the 620-byte installed tick to its reviewed committed revision.
    tick_text = subprocess.run(
        ("git", "show", "7456f90:payload/systick_home_tile.S"),
        cwd=ROOT, check=True, capture_output=True, text=True).stdout
    stock_tick_source = output / "systick-stock.S"
    stock_tick_source.write_text(tick_text.replace(
        '"archive_gc_refresh_inline.inc"',
        '"' + (ROOT / "payload/archive_gc_refresh_inline.inc").as_posix() + '"'),
        encoding="utf-8")
    anchor = "chain:\n#ifdef EVO_GC_REFRESH_INLINE"
    call = ("chain:\n    mov r7,lr\n    ldr r0,=0x2014063c\n"
            "    ldr r0,[r0]\n    subs r0,#255\n"
            "    ldrb r1,[r0]\n    cmp r1,#255\n    beq prompt_helper_absent\n"
            "    blx r0\nprompt_helper_absent:\n    mov lr,r7\n"
            "#ifdef EVO_GC_REFRESH_INLINE")
    if tick_text.count(anchor) != 1:
        raise RuntimeError("tick chain anchor changed")
    tick_text = tick_text.replace(anchor, call).replace(
        '"archive_gc_refresh_inline.inc"',
        '"' + (ROOT / "payload/archive_gc_refresh_inline.inc").as_posix() + '"')
    tick_source.write_text(tick_text, encoding="utf-8")
    old_tick, _ = compile_payload(stock_tick_source,
                                  output / "old-tick", TICK_DEFINES)
    new_tick, _ = compile_payload(tick_source, output / "new-tick", TICK_DEFINES)
    helper_object = output / "helper.o"
    subprocess.run(("arm-none-eabi-gcc", "-x", "assembler-with-cpp",
                    "-mcpu=cortex-m33", "-mthumb", "-I", str(ROOT / "payload"),
                    f"-DEVO_EVCOMP_LENGTH={carrier_length}",
                    "-c", str(ROOT / "payload/reset_prompt_auto_evop_bank_guest.S"),
                    "-o", str(helper_object)), check=True)
    symbols = subprocess.check_output(("arm-none-eabi-nm", str(helper_object)), text=True)
    reloc = subprocess.check_output(("arm-none-eabi-readelf", "-r", str(helper_object)), text=True)
    if "00000300 T evo_entry" not in symbols or "There are no relocations" not in reloc:
        raise RuntimeError("auto-EVOP helper entry or relocations differ")
    helper_file = output / "helper.bin"
    subprocess.run(("arm-none-eabi-objcopy", "-O", "binary", str(helper_object),
                    str(helper_file)), check=True)
    helper = helper_file.read_bytes()
    if (len(old_tick) != 620 or old_data[5120:5740] != old_tick or
            old_data[5740:5760] != b"\xff" * 20 or
            len(new_tick) != 640 or len(helper) > 1024):
        raise RuntimeError("tick trampoline or prompt helper does not fit slots")
    data = bytearray(old_data + b"\xff" * 1024)
    data[0x234:0x236] = b"\xa0\x22"  # Boot hook copies 160 tick words.
    data[5120:5760] = new_tick
    data[6144:6144 + len(helper)] = helper
    header = bytearray(old_header)
    struct.pack_into("<I", header, 16, EXTENDED_LENGTH)
    if (data[6000:6009] != b"EvoColor\0" or
            header[:4] != b"2TE#" or
            source[16 + free_header:16 + free_header + 44] != b"\xff" * 44):
        raise RuntimeError("replacement data or header layout differs")
    (output / "GCFIXC.data.bin").write_bytes(data)
    (output / "GCFIXC.header.bin").write_bytes(header)
    stages_dir = output / "stages"
    stages_dir.mkdir()
    required_headers = tuple((item.header,
                              fnv1a(source[16 + item.header:16 + item.header + 44]))
                             for item in (old, marker, active["EVCKPA"]))
    stages = []
    for offset in range(0, EXTENDED_LENGTH, 256):
        part = bytes(data[offset:offset + 256])
        if part == b"\xff" * 256:
            continue
        # The stage's own prefix/erased check covers its 256-byte target.
        # Fingerprint only the untouched suffix so a power loss after a
        # complete-word prefix in stage zero can resume safely.
        preflight = ((new_start + 256, EXTENDED_LENGTH + 44 - 256,
                      fnv1a(b"\xff" * (EXTENDED_LENGTH + 44 - 256))) if offset == 0
                     else (new_start, offset, fnv1a(data[:offset])))
        stages.append(make_stage(stages_dir, offset // 256, "data", new_start + offset,
                                 part, preflight=preflight,
                                 required_headers=required_headers))
    stages.append(make_stage(stages_dir, 28, "header-tail", free_header + 4,
                             header[4:], preflight=(new_start, EXTENDED_LENGTH,
                                                     fnv1a(data)),
                             required_headers=required_headers))
    # Retire before activating the new header. Two active GCFIXC records make
    # the next guest boot/USB transfer fail, so that intermediate state is
    # forbidden. A power loss here leaves no GCFIXC until stage 30 resumes.
    layout = Layout(free_header=free_header, old_header=old.header,
                    old_record_fnv=fnv1a(old_data + old_header),
                    required_headers=required_headers,
                    old_name="GCFIXC", new_name="GCFIXC")
    retire = retire_source(new_start, fnv1a(data), layout,
                           new_data_size=EXTENDED_LENGTH,
                           extra_required_spans=((new_start, EXTENDED_LENGTH + 44,
                                                  fnv1a(data + b"\xff" * 4 + header[4:])),
                                                 (marker.data, marker.length + 44,
                                                  fnv1a(source[16 + marker.data:
                                                              16 + marker.header + 44]))))
    original_erased = f"0x{fnv1a(b'\xff' * 44):08x}"
    original_old_start = f"0x{old.header - 4096:08x}"
    if (retire.count(original_erased) != 1 or
            retire.count(original_old_start) != 1 or
            retire.count("ldr r1,=4140") != 1):
        raise RuntimeError("retirement guard anchors changed")
    retire = retire.replace(original_erased,
                            f"0x{fnv1a(b'\xff' * 4 + header[4:]):08x}")
    retire = retire.replace(original_old_start, f"0x{old.data:08x}")
    retire = retire.replace("ldr r1,=4140", "ldr r1,=6188")
    retire_source_file = stages_dir / "stage-29-retire.S"
    retire_program = stages_dir / "stage-29-retire.py"
    retire_source_file.write_text(retire, encoding="utf-8")
    run(stages_dir / "stage-29-retire-build.txt", "python",
        str(ROOT / "tools/build.py"), str(retire_source_file),
        "--output", str(retire_program))
    stages.append({"index": 29, "label": "retire-old-GCFIXC",
                   "target_vma": f"0x{old.header + 4:08x}", "bytes": 1,
                   "program": str(retire_program),
                   "program_sha256": digest(retire_program.read_bytes())})
    retired_header = bytearray(old_header)
    retired_header[4] = 0
    stages.append(make_stage(stages_dir, 30, "header-magic", free_header,
                             header[:4], preflight=(new_start,
                                                    EXTENDED_LENGTH + 44,
                                                    fnv1a(data + b"\xff" * 4 +
                                                          header[4:])),
                             required_headers=((old.header, fnv1a(retired_header)),
                                               (marker.header, fnv1a(source[16 + marker.header:16 + marker.header + 44])),
                                               (active["EVCKPA"].header, fnv1a(source[16 + active["EVCKPA"].header:16 + active["EVCKPA"].header + 44])))))
    result = {
        "scope": "source-built guarded GCFIXC replacement; emulator only",
        "source_sha256": SOURCE_SHA256,
        "old_record_header": f"0x{old.header:08x}",
        "new_record_data": f"0x{new_start:08x}",
        "new_record_header": f"0x{free_header:08x}",
        "new_data_sha256": digest(data),
        "new_header_sha256": digest(header),
        "carrier_length": carrier_length,
        "tick_bytes": len(new_tick), "helper_bytes": len(helper),
        "stages": stages,
    }
    (output / "manifest.json").write_text(json.dumps(result, indent=2) + "\n",
                                            encoding="utf-8")
    return result


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--carrier-length", type=int, default=1340)
    args = parser.parse_args()
    print(json.dumps(build(args.output, carrier_length=args.carrier_length), indent=2))
