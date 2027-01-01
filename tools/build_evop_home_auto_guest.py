"""Build one disposable hook with Archive EVIC icons and EVCOMP boot resume.

This only produces emulator bytes. It does not transfer or arm a calculator.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import subprocess

from audit_launcher_registry import ROOT
from archive_checkpoint_scan import entries
from build import compile_payload
from build_evop_home_runtime_guest import build as build_runtime
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256


TICK_DEFINES = ("EVO_HOME_ICON_PROVIDER_RAM=0x20140634",
                "EVO_GC_REFRESH_INLINE=1", "EVO_GC_RUNNER=1",
                "EVO_HOME_RESTORE_15=1", "EVO_HOME18_GUEST=1",
                "EVO_HOME18_ASSETS_GUEST=1")


def sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def build(output: Path, sources: tuple[bytes, bytes], *,
          carrier_length: int = 2520,
          retire_old_e: bool = True) -> tuple[bytes, bytes, dict]:
    if not 1024 <= carrier_length <= 8192 or carrier_length % 4:
        raise ValueError("EVCOMP carrier length must be aligned and 1024..8192")
    if output.exists():
        raise RuntimeError("use a fresh disposable build directory")
    output.mkdir(parents=True)
    tick_text = (ROOT / "payload/systick_home_tile.S").read_text(encoding="utf-8")
    anchor = "chain:\n#ifdef EVO_HOME18_GUEST"
    if tick_text.count(anchor) != 1:
        raise RuntimeError("pinned tick chain anchor differs")
    stock = output / "stock-tick.S"
    modified = output / "auto-tick.S"
    include = '"' + (ROOT / "payload/archive_gc_refresh_inline.inc").as_posix() + '"'
    stock.write_text(tick_text.replace('"archive_gc_refresh_inline.inc"', include),
                     encoding="utf-8")
    modified.write_text(tick_text.replace(
        anchor,
        "chain:\n    mov r7,lr\n    ldr r0,=0x20142301\n"
        "    ldrb r1,[r0]\n    cmp r1,#255\n    beq prompt_helper_absent\n"
        "    blx r0\nprompt_helper_absent:\n    mov lr,r7\n"
        "#ifdef EVO_HOME18_GUEST").replace(
            '"archive_gc_refresh_inline.inc"', include), encoding="utf-8")
    stock_tick, _ = compile_payload(stock, output / "stock-tick", TICK_DEFINES)
    auto_tick, _ = compile_payload(modified, output / "auto-tick", TICK_DEFINES)
    if len(stock_tick) != 732 or len(auto_tick) > 1024 or len(auto_tick) % 4:
        raise RuntimeError("Home18 tick size is outside its slot")
    runtime, _header, runtime_manifest = build_runtime(
        output / "runtime", sources, tick_words=len(auto_tick) // 4,
        extra_hook_defines=("EVO_GC_PROMPT_HELPER_RAM=0x20142000",
                            "EVO_GC_PROMPT_HELPER_OFFSET=13056"),
        retire_old_e=retire_old_e)
    runtime_length = len(runtime)
    helper_offset = runtime_length
    data_length = runtime_length + 1024
    if (runtime_length != 13056 or data_length > 16384 or
            runtime[5120:5120 + len(stock_tick)] != stock_tick or
            runtime[5120 + len(stock_tick):5120 + len(auto_tick)] !=
            b"\xff" * (len(auto_tick) - len(stock_tick))):
        raise RuntimeError("runtime Home18 tick or helper slot differs")

    helper_object = output / "helper.o"
    subprocess.run(("arm-none-eabi-gcc", "-x", "assembler-with-cpp",
                    "-mcpu=cortex-m33", "-mthumb", "-I", str(ROOT / "payload"),
                    f"-DEVO_EVCOMP_LENGTH={carrier_length}",
                    f"-DEVO_GCFIXC_LENGTH={data_length}",
                    "-c", str(ROOT / "payload/reset_prompt_auto_evop_bank_guest.S"),
                    "-o", str(helper_object)), check=True)
    symbols = subprocess.check_output(("arm-none-eabi-nm", str(helper_object)), text=True)
    reloc = subprocess.check_output(("arm-none-eabi-readelf", "-r", str(helper_object)),
                                    text=True)
    if "00000300 T evo_entry" not in symbols or "There are no relocations" not in reloc:
        raise RuntimeError("prompt helper entry or relocations changed")
    helper_file = output / "helper.bin"
    subprocess.run(("arm-none-eabi-objcopy", "-O", "binary", str(helper_object),
                    str(helper_file)), check=True)
    helper = helper_file.read_bytes()
    if len(helper) > 1024 or helper_offset + 768 != data_length - 256:
        raise RuntimeError("prompt helper exceeds final Archive bank")

    data = bytearray(runtime + b"\xff" * 1024)
    data[20:28] = b"GCFIXC\0\0"
    data[5120:5120 + len(auto_tick)] = auto_tick
    data[helper_offset:helper_offset + len(helper)] = helper
    source = SOURCE.read_bytes()
    old = [item for item in entries(source)
           if item.name == "GCFIXC" and item.status == 255]
    if sha(source) != SOURCE_SHA256 or len(old) != 1 or old[0].length != 6144:
        raise RuntimeError("pinned old GCFIXC fixture differs")
    meta = bytearray(source[16 + old[0].header:16 + old[0].header + 44])
    struct.pack_into("<I", meta, 16, data_length)
    result = {"scope": "guest-only combined runtime EVIC and auto EVCOMP hook",
              "retire_old_e": retire_old_e,
              "data_sha256": sha(data), "data_bytes": len(data),
              "header_sha256": sha(meta), "tick_bytes": len(auto_tick),
              "helper_bytes": len(helper), "helper_offset": helper_offset,
              "carrier_length": carrier_length, "runtime": runtime_manifest}
    (output / "GCFIXC.data.bin").write_bytes(data)
    (output / "GCFIXC.header.bin").write_bytes(meta)
    (output / "manifest.json").write_text(json.dumps(result, indent=2) + "\n",
                                           encoding="utf-8")
    return bytes(data), bytes(meta), result
