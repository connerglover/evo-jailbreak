"""Build a disposable 8 KiB EVOP record with typed RAM read callbacks.

This is a source-built layout experiment, not a v7 stage or hardware package.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import tempfile

from audit_launcher_registry import ROOT, audit
from build import compile_payload
from build_evo_program import build as build_program
from probe_evop_runner import boot, launch
from probe_gc_boot_app import fixture
from validate_archive_wrap import HOME_SHA256, run


RUNNER_RAM = 0x20160000
RUNNER_OFFSET = 3072
RECORD_BYTES = 8192
OLD_INFO_OFFSET = 3824
APP_INFO_BYTES = 204
LIST_FILE = ROOT / ".build/ram-list-layout-xuzc_6o0/EVLST.8xl2"
LIST_SHA256 = "1ed446bbe23c5f6bb4d7258c5e924d99b995494b1c270812f3d74281ac796d75"
HELPER = """
__attribute__((used, noinline))
static int32_t runner_read_ram_typed(const char *name, void *data,
                                      uint32_t capacity) {
    if (!name) return EVO_PROGRAM_BAD_ARGUMENT;
    if (name[0] == 'P' && name[1] == ':')
        return evo_ram_read_typed(name + 2, EVO_RAM_VAR_PYTHON, data, capacity);
    if (name[0] == 'L' && name[1] == ':')
        return evo_ram_read_typed(name + 2, EVO_RAM_VAR_LIST, data, capacity);
    return EVO_PROGRAM_BAD_ARGUMENT;
}
"""
PROGRAM = r'''
#include "evo_program.h"
int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1)) return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0]) {
        uint8_t data[64], small = 0x5au;
        uint16_t list[16];
        int32_t count = evo_read_var(api, "P:LOADMOD", 0, 0);
        int32_t failure = 0, mode = 0;
        if (api->read_var == 0 || api->write_var != 0) failure = 1;
        else if (count >= 5 && count <= (int32_t)sizeof(data)) {
            mode = 1;
            if (evo_read_var(api, "P:LOADMOD", data, (uint32_t)count) != count)
                failure = 3;
            else if (data[0] != 'p' || data[1] != 'r' || data[2] != 'i' ||
                     data[3] != 'n' || data[4] != 't') failure = 4;
            else if (evo_read_var(api, "P:LOADMOD", &small, 1u) !=
                     EVO_PROGRAM_BAD_ARGUMENT || small != 0x5au) failure = 5;
            else if (evo_read_var(api, "P:MISSING", data, sizeof(data)) !=
                     EVO_PROGRAM_UNAVAILABLE) failure = 6;
            else if (evo_read_var(api, "P:EVMOD", data, sizeof(data)) !=
                     EVO_PROGRAM_UNAVAILABLE) failure = 7;
            else if (evo_read_var(api, "P:loadmod", data, sizeof(data)) !=
                     EVO_PROGRAM_BAD_ARGUMENT) failure = 8;
            else if (evo_read_var(api, "LOADMOD", data, sizeof(data)) !=
                     EVO_PROGRAM_BAD_ARGUMENT) failure = 9;
        } else if (evo_read_var(api, "L:EVLST", 0, 0) == 22) {
            mode = 2;
            if (evo_read_var(api, "L:EVLST", list, sizeof(list)) != 22 ||
                    list[0] != 0xe5u || list[10] != 0xd9u) failure = 11;
            else if (evo_read_var(api, "L:EVLST", &small, 1u) !=
                     EVO_PROGRAM_BAD_ARGUMENT || small != 0x5au) failure = 12;
            else if (evo_read_var(api, "P:EVLST", 0, 0) !=
                     EVO_PROGRAM_UNAVAILABLE) failure = 13;
        } else failure = 2;
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      failure == 0 ? (mode == 1 ? 0x07e0u : 0x001fu) :
                      0xf800u | ((uint16_t)failure << 5));
    }
    if (evo_key_token(event) == 0xe0c8u) return EVO_PROGRAM_EXIT;
    return EVO_PROGRAM_CONTINUE;
}
'''


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def helper_offset(obj: Path) -> int:
    symbols = subprocess.check_output(
        ["arm-none-eabi-nm", "--defined-only", str(obj)], text=True)
    match = re.search(r"^([0-9a-f]+)\s+[Tt]\s+runner_read_ram_typed$",
                      symbols, re.MULTILINE)
    if not match:
        raise RuntimeError("RAM reader symbol was not emitted")
    return int(match.group(1), 16)


def build_runner(output: Path) -> tuple[bytes, int]:
    original = (ROOT / "payload/evo_program_runner.c").read_text(encoding="ascii")
    marker = "        api->read_var = 0;"
    if original.count(marker) != 1:
        raise RuntimeError("runner API initialization changed")

    def compile_with(pointer: int, label: str) -> tuple[bytes, int]:
        source = output / f"runner-{label}.c"
        source.write_text(original.replace(
            marker, "        api->read_var = (int32_t (*)(const char *, void *, uint32_t))"
                    f"(uintptr_t)0x{pointer:08x}u;") + HELPER, encoding="ascii")
        code, _ = compile_payload(source, output / label)
        return code, helper_offset(output / label / "payload.o")

    pointer = RUNNER_RAM | 1
    for attempt in range(4):
        final, offset = compile_with(pointer, f"pass-{attempt}")
        expected = (RUNNER_RAM + offset) | 1
        if expected == pointer:
            break
        pointer = expected
    else:
        raise RuntimeError("runner helper address did not converge")
    if len(final) % 4 or pointer < RUNNER_RAM or pointer >= RUNNER_RAM + len(final):
        raise RuntimeError("runner code is misaligned or helper pointer is outside it")
    return final, pointer


def build_flash(output: Path, runner: bytes) -> tuple[Path, dict]:
    fixture_dir = output / "fixture"
    fixture_dir.mkdir()
    flash, meta = fixture(fixture_dir, runner=True)
    image = bytearray(flash.read_bytes())
    header = int(meta["boot_header_vma"], 16)
    old_start = int(meta["boot_data_vma"], 16)
    if header - old_start != 4096:
        raise RuntimeError("source is not the 4 KiB runner fixture")
    new_start = header - RECORD_BYTES
    if image[16 + new_start:16 + old_start] != b"\xff" * (old_start - new_start):
        raise RuntimeError("8 KiB record would overwrite occupied Archive")
    old_data = image[16 + old_start:16 + header]
    info_offset = (RUNNER_OFFSET + len(runner) + 31) & ~31
    if info_offset + APP_INFO_BYTES > RECORD_BYTES:
        raise RuntimeError("8 KiB record cannot hold runner and App info")
    data = bytearray(b"\xff" * RECORD_BYTES)
    data[:RUNNER_OFFSET] = old_data[:RUNNER_OFFSET]
    data[RUNNER_OFFSET:RUNNER_OFFSET + len(runner)] = runner
    data[info_offset:info_offset + APP_INFO_BYTES] = old_data[
        OLD_INFO_OFFSET:OLD_INFO_OFFSET + APP_INFO_BYTES]

    hook_source = (ROOT / "payload/archive_gc_boot.S").read_text(encoding="ascii")
    marker = "#define EVO_GC_APP_INFO_OFFSET 3824"
    if hook_source.count(marker) != 1:
        raise RuntimeError("App info source in boot hook changed")
    new_hook = output / "archive_gc_boot_v8.S"
    new_hook.write_text(hook_source, encoding="ascii")
    defines = (
        f"EVO_GC_APP_INFO_OFFSET={info_offset}",
        f"EVO_GC_TICK_WORDS={meta['tick_bytes'] // 4}",
        f"EVO_GC_PROVIDER_WORDS={meta['provider_bytes'] // 4}",
        f"EVO_GC_TITLE_OFFSET={meta['title_offset']}",
        f"EVO_GC_TICK_OFFSET={meta['tick_offset']}",
        f"EVO_GC_PROVIDER_OFFSET={meta['provider_offset']}",
        f"EVO_GC_RUNNER_WORDS={len(runner) // 4}",
    )
    hook, _ = compile_payload(new_hook, output / "boot-hook", defines)
    if len(hook) > meta["hook_bytes"] or 112 + len(hook) > meta["title_offset"]:
        raise RuntimeError("v8 boot hook exceeds its original slot")
    data[112:112 + meta["hook_bytes"]] = b"\xff" * meta["hook_bytes"]
    data[112:112 + len(hook)] = hook
    image[16 + new_start:16 + header] = data
    struct.pack_into("<I", image, 16 + header + 16, RECORD_BYTES)
    flash.write_bytes(image)
    return flash, {"record_bytes": RECORD_BYTES, "runner_bytes": len(runner),
                   "runner_offset": RUNNER_OFFSET, "app_info_offset": info_offset,
                   "boot_hook_bytes": len(hook), "record_data_vma": new_start,
                   "record_header_vma": header}


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    if not LIST_FILE.is_file() or digest(LIST_FILE.read_bytes()) != LIST_SHA256:
        raise RuntimeError("stock RAM list fixture differs")
    output = Path(tempfile.mkdtemp(prefix="evop-v8-read-var-", dir=ROOT / ".build"))
    runner, pointer = build_runner(output)
    flash, layout = build_flash(output, runner)
    before = flash.read_bytes()
    boot(output, "home", cli, bundle, flash)
    source = output / "read_var.c"
    source.write_text(PROGRAM, encoding="ascii")
    carrier = output / "RVPROB.py"
    build_program(source, output / "RVPROB.evop", carrier, linked=True)
    run(output / "send-probe.txt", str(sender), str(bundle), str(flash),
        str(carrier), "RVPROB", str(output / "probe.state"), "--archive")
    archived = output / "EVMOD.py"
    archived.write_text("print('ARCHIVED')\n", encoding="ascii")
    run(output / "send-archive.txt", str(sender), str(bundle), str(flash),
        str(archived), "EVMOD", str(output / "archive.state"), "--archive")
    absent_home = boot(output, "absent-home", cli, bundle, flash)
    absent = launch(output, "absent", cli, bundle, flash, absent_home,
                    "down down down down enter wait=300")
    if absent.getpixel((100, 100)) != (255, 8, 0):
        raise RuntimeError("absent RAM script did not refuse")
    launch(output, "absent-exit", cli, bundle, flash,
           output / "absent.state", "yequ wait=300")
    if digest((output / "absent-exit.png").read_bytes()) != HOME_SHA256:
        raise RuntimeError("absent RAM result did not exit Home")
    script = output / "LOADMOD.py"
    script.write_text("print('RAMMARK')\n", encoding="ascii")
    run(output / "send-ram.txt", str(sender), str(bundle), str(flash),
        str(script), "LOADMOD", str(output / "ready.state"))
    python_screen = launch(output, "python-read", cli, bundle, flash,
                           output / "ready.state",
                           "on wait=300 down down down down enter wait=300")
    if python_screen.getpixel((100, 100)) != (0, 255, 0):
        raise RuntimeError("v8 read_var callback did not read RAM Python source")
    launch(output, "python-exit", cli, bundle, flash,
           output / "python-read.state", "yequ wait=300")
    if digest((output / "python-exit.png").read_bytes()) != HOME_SHA256:
        raise RuntimeError("v8 Python read App did not exit to Home")
    run(output / "send-list.txt", str(sender), str(bundle), str(flash),
        str(LIST_FILE), "EVLST", str(output / "list.state"), "--ram-list-file")
    screen = launch(output, "list-read", cli, bundle, flash,
                    output / "list.state",
                    "on wait=300 down down down down enter wait=300")
    if screen.getpixel((100, 100)) != (0, 0, 255):
        raise RuntimeError("v8 read_var callback did not read RAM list tokens")
    launch(output, "list-exit", cli, bundle, flash,
           output / "list-read.state", "yequ wait=300")
    if digest((output / "list-exit.png").read_bytes()) != HOME_SHA256:
        raise RuntimeError("v8 list read App did not exit to Home")
    legacy = output / "COLTOG.py"
    build_program(ROOT / "sdk/examples/color_toggle.c",
                  output / "COLTOG.evop", legacy)
    run(output / "send-legacy.txt", str(sender), str(bundle), str(flash),
        str(legacy), "COLTOG", str(output / "legacy.state"), "--archive")
    legacy_home = boot(output, "legacy-home", cli, bundle, flash)
    legacy_screen = launch(output, "legacy-open", cli, bundle, flash,
                           legacy_home, "down down down down enter wait=300")
    if (legacy_screen.getpixel((10, 10)) != (0, 0, 165) or
            legacy_screen.getpixel((150, 80)) != (0, 255, 255)):
        raise RuntimeError("existing v1 Color Toggle carrier no longer opens")
    launch(output, "legacy-exit", cli, bundle, flash,
           output / "legacy-open.state", "yequ wait=300")
    if digest((output / "legacy-exit.png").read_bytes()) != HOME_SHA256:
        raise RuntimeError("existing v1 Color Toggle carrier no longer exits")
    after = flash.read_bytes()
    if after[16 + 0x380000:16 + 0x680000] != before[16 + 0x380000:16 + 0x680000]:
        raise RuntimeError("guest transfer changed signed images")
    result = {**layout, "runner_sha256": digest(runner),
              "read_callback_thumb_pointer": f"0x{pointer:08x}",
              "ram_python_source_read": True,
              "ram_list_tokens_read": True,
              "absent_and_archived_ram_scripts_refused": True,
              "existing_v1_color_toggle_open_and_exit": True,
              "home_exit": True,
              "signed_images_unchanged": True,
              "scope": "host-laid 8 KiB record, disposable emulator only; not v7 package",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
