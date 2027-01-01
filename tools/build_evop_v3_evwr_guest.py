"""Build a disposable EVOP v3 EVWR runner for OS 7.1 emulator controls."""

from __future__ import annotations

import hashlib
from pathlib import Path
import re
import struct
import subprocess

from audit_launcher_registry import ROOT
from build import compile_payload
import validate_evop_runner_read_var_capacity as v8


RECORD_BYTES = 12288
STATE_RAM = 0x20164000
API_RAM = 0x20164100


def symbol(obj: Path, name: str) -> int:
    symbols = subprocess.check_output(
        ["arm-none-eabi-nm", "--defined-only", str(obj)], text=True)
    match = re.search(rf"^([0-9a-f]+)\s+[Tt]\s+{name}$", symbols, re.MULTILINE)
    if not match:
        raise RuntimeError(f"runner symbol {name} missing")
    return int(match.group(1), 16)


def build(output: Path) -> tuple[bytes, dict]:
    output.mkdir(parents=True, exist_ok=True)
    original = (ROOT / "payload/evo_program_runner.c").read_text("ascii")
    markers = ('#include "evo_program.h"',
               '        api->size = sizeof(*api);',
               '        api->read_var = 0;',
               '        api->write_var = 0;',
               '#define RUNNER_STATE ((volatile uint32_t *)0x20161000u)',
               '#define RUNNER_API ((evo_program_api_v1 *)0x20161100u)')
    if any(original.count(marker) != 1 for marker in markers):
        raise RuntimeError("v1 runner injection points differ")
    helper = (ROOT / "sdk/evo_var_write_v3_guest.c").read_text("ascii")

    def compile_with(read_pointer: int, write_pointer: int, label: str):
        source = original.replace(markers[0],
            '#include "evo_program_v3.h"\n#include "evo_ram_list.h"')
        source = source.replace(markers[4],
            f'#define RUNNER_STATE ((volatile uint32_t *)0x{STATE_RAM:08x}u)')
        source = source.replace(markers[5],
            f'#define RUNNER_API ((evo_program_api_v1 *)0x{API_RAM:08x}u)')
        source = source.replace(markers[1],
            '        api->size = sizeof(evo_program_api_v3);')
        source = source.replace(markers[2],
            '        api->read_var = (int32_t (*)(const char *, void *, uint32_t))'
            f'(uintptr_t)0x{read_pointer:08x}u;')
        source = source.replace(markers[3],
            '        api->write_var = 0;\n'
            '        evo_program_api_v3 *v3 = (evo_program_api_v3 *)api;\n'
            '        v3->v2.version = EVO_PROGRAM_ABI_V2;\n'
            '        v3->v2.capabilities = 0u;\n'
            '        v3->v2.write_typed = 0;\n'
            '        v3->version = EVO_PROGRAM_ABI_V3;\n'
            '        v3->capabilities = EVO_V3_CAP_REPLACE_LIST_ONE | '
            'EVO_V3_CAP_REPLACE_APPVAR_ONE;\n'
            '        v3->write_request = (int32_t (*)(const void *, uint32_t))'
            f'(uintptr_t)0x{write_pointer:08x}u;')
        path = output / f"runner-{label}.c"
        path.write_text(source + v8.HELPER + helper, encoding="ascii")
        code, _ = compile_payload(path, output / label)
        obj = output / label / "payload.o"
        return (code, symbol(obj, "runner_read_ram_typed"),
                symbol(obj, "runner_write_request_v3"))

    read_pointer = write_pointer = v8.RUNNER_RAM | 1
    for attempt in range(5):
        code, read_offset, write_offset = compile_with(
            read_pointer, write_pointer, f"pass-{attempt}")
        actual_read = (v8.RUNNER_RAM + read_offset) | 1
        actual_write = (v8.RUNNER_RAM + write_offset) | 1
        if (actual_read, actual_write) == (read_pointer, write_pointer):
            break
        read_pointer, write_pointer = actual_read, actual_write
    else:
        raise RuntimeError("v3 runner pointer layout did not converge")
    if (len(code) % 4 or v8.RUNNER_RAM + len(code) > 0x20163000 or
            len(code) + v8.RUNNER_OFFSET + v8.APP_INFO_BYTES > RECORD_BYTES):
        raise RuntimeError("v3 runner exceeds resident record slot")
    return code, {"runner_bytes": len(code),
                  "runner_sha256": hashlib.sha256(code).hexdigest(),
                  "read_pointer": f"0x{read_pointer:08x}",
                  "write_pointer": f"0x{write_pointer:08x}",
                  "api_ram": f"0x{API_RAM:08x}"}


def build_flash(output: Path, runner: bytes) -> tuple[Path, dict]:
    """Lay out the larger runner without v8's 12-bit App-info offset limit."""
    fixture_dir = output / "fixture"
    fixture_dir.mkdir()
    flash, meta = v8.fixture(fixture_dir, runner=True)
    image = bytearray(flash.read_bytes())
    header = int(meta["boot_header_vma"], 16)
    old_start = int(meta["boot_data_vma"], 16)
    if header - old_start != 4096:
        raise RuntimeError("source is not the 4 KiB runner fixture")
    new_start = header - RECORD_BYTES
    if image[16 + new_start:16 + old_start] != b"\xff" * (old_start - new_start):
        raise RuntimeError("v3 resident span is occupied")
    old_data = image[16 + old_start:16 + header]
    info_offset = (v8.RUNNER_OFFSET + len(runner) + 31) & ~31
    if info_offset + v8.APP_INFO_BYTES > RECORD_BYTES:
        raise RuntimeError("v3 runner and App info exceed resident record")
    data = bytearray(b"\xff" * RECORD_BYTES)
    data[:v8.RUNNER_OFFSET] = old_data[:v8.RUNNER_OFFSET]
    data[v8.RUNNER_OFFSET:v8.RUNNER_OFFSET + len(runner)] = runner
    data[info_offset:info_offset + v8.APP_INFO_BYTES] = old_data[
        v8.OLD_INFO_OFFSET:v8.OLD_INFO_OFFSET + v8.APP_INFO_BYTES]
    hook_source = (ROOT / "payload/archive_gc_boot.S").read_text("ascii")
    anchor = "    add.w r0,r0,#EVO_GC_APP_INFO_OFFSET"
    if hook_source.count(anchor) != 1:
        raise RuntimeError("App info hook addressing changed")
    hook_source = hook_source.replace(
        anchor, "    movw r1,#EVO_GC_APP_INFO_OFFSET\n    add r0,r1")
    hook_path = output / "archive_gc_boot_v3.S"
    hook_path.write_text(hook_source, encoding="ascii")
    defines = (
        f"EVO_GC_APP_INFO_OFFSET={info_offset}",
        f"EVO_GC_TICK_WORDS={meta['tick_bytes'] // 4}",
        f"EVO_GC_PROVIDER_WORDS={meta['provider_bytes'] // 4}",
        f"EVO_GC_TITLE_OFFSET={meta['title_offset']}",
        f"EVO_GC_TICK_OFFSET={meta['tick_offset']}",
        f"EVO_GC_PROVIDER_OFFSET={meta['provider_offset']}",
        f"EVO_GC_RUNNER_WORDS={len(runner) // 4}",
    )
    hook, _ = compile_payload(hook_path, output / "boot-hook", defines)
    if (112 + len(hook) > meta["title_offset"] or
            old_data[112 + meta["hook_bytes"]:112 + len(hook)] !=
            b"\xff" * max(0, len(hook) - meta["hook_bytes"])):
        raise RuntimeError("v3 App-info addressing exceeds original hook slot")
    data[112:112 + len(hook)] = b"\xff" * len(hook)
    data[112:112 + len(hook)] = hook
    image[16 + new_start:16 + header] = data
    struct.pack_into("<I", image, 16 + header + 16, RECORD_BYTES)
    flash.write_bytes(image)
    return flash, {"record_bytes": RECORD_BYTES, "runner_bytes": len(runner),
                   "runner_offset": v8.RUNNER_OFFSET,
                   "app_info_offset": info_offset, "boot_hook_bytes": len(hook),
                   "record_data_vma": new_start, "record_header_vma": header}
