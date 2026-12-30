"""Validate bounded typed RAM reads in a disposable EVOP emulator fixture."""

from __future__ import annotations

import json
import hashlib
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT, audit
from build_evo_program import build
from archive_checkpoint_scan import entries
from probe_evop_runner import launch
from validate_archive_wrap import run


SOURCE_FLASH = ROOT / ".build/dynamic-gc-one-reset-2yw0a9nk/working.flash"
SOURCE_SHA256 = "dd431b92fa06dc04079562c127247494c19f843aeb3720279aa295ec18e5cbc5"
RUNNER_SHA256 = "d85c0aa263ac51e35ffa1ddd29db67601c21fd77e661886decbf9cdac38369c7"
RUNNER_BYTES = 736
LIST_FILE = ROOT / ".build/ram-list-layout-xuzc_6o0/EVLST.8xl2"
PROBE = r'''
#include "evo_program.h"

static int python_error(void) {
    uint8_t bytes[64];
    uint8_t small = 0x5au;
    int32_t size = evo_ram_read_typed("LOADMOD", EVO_RAM_VAR_PYTHON, 0, 0);
    if (size < 0) return 10 - size;
    if (size < 5 || size > 64) return 20 + (size & 7);
    if (evo_ram_read_typed("LOADMOD", EVO_RAM_VAR_PYTHON,
                           bytes, sizeof(bytes)) != size) return 2;
    if (bytes[0] != 'p' || bytes[1] != 'r') return 3;
    if (evo_ram_read_typed("LOADMOD", EVO_RAM_VAR_PYTHON,
                           &small, 1) != EVO_PROGRAM_BAD_ARGUMENT ||
            small != 0x5au) return 4;
    if (evo_ram_read_typed("LOADMOD", 99, 0, 0) !=
            EVO_PROGRAM_BAD_ARGUMENT) return 5;
    if (evo_ram_read_typed("LOADMOD", EVO_RAM_VAR_LIST, 0, 0) !=
            EVO_PROGRAM_BAD_ARGUMENT) return 6;
    return 0;
}

static int list_error(void) {
    uint16_t tokens[16];
    uint16_t odd_storage[2] = {0x5a5au, 0x5a5au};
    uint8_t *small = (uint8_t *)odd_storage;
    if (evo_ram_read_typed("EVLST", EVO_RAM_VAR_LIST, 0, 0) != 22) return 1;
    if (evo_ram_read_typed("EVLST", EVO_RAM_VAR_LIST,
                           tokens, sizeof(tokens)) != 22) return 2;
    if (tokens[0] != 0xe5u || tokens[10] != 0xd9u) return 3;
    if (evo_ram_read_typed("EVLST", EVO_RAM_VAR_LIST,
                           small, 1) != EVO_PROGRAM_BAD_ARGUMENT ||
            small[0] != 0x5au) return 4;
    if (evo_ram_read_typed("EVLST", EVO_RAM_VAR_LIST,
                           small + 1, 22) != EVO_PROGRAM_BAD_ARGUMENT ||
            small[1] != 0x5au) return 5;
    if (evo_ram_read_typed("EVLST", EVO_RAM_VAR_PYTHON, 0, 0) !=
            EVO_PROGRAM_UNAVAILABLE) return 6;
    return 0;
}

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0]) {
        int python = python_error();
        int list = list_error();
        int failure = python ? python : list;
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      !python ? 0x07e0u : !list ? 0x001fu :
                      (uint16_t)(0xf800u | (uint16_t)failure));
    }
    if (evo_key_token(event) == 0xe0c8u) return EVO_PROGRAM_EXIT;
    return EVO_PROGRAM_CONTINUE;
}
'''


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    if not SOURCE_FLASH.is_file() or not LIST_FILE.is_file():
        raise RuntimeError("measured runner or stock RAM list fixture is missing")
    fixture = SOURCE_FLASH.read_bytes()
    if hashlib.sha256(fixture).hexdigest() != SOURCE_SHA256:
        raise RuntimeError("v5 fixture SHA differs; refusing an unmeasured runner")
    records = [e for e in entries(fixture) if e.name == "GCFIXC" and e.status == 255]
    if len(records) != 1 or hashlib.sha256(
            fixture[16 + records[0].data + 3072:
                    16 + records[0].data + 3072 + RUNNER_BYTES]).hexdigest() != RUNNER_SHA256:
        raise RuntimeError("v5 runner slot differs from the relocated image")
    output = Path(tempfile.mkdtemp(prefix="evop-ram-typed-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    flash.write_bytes(fixture)
    signed = flash.read_bytes()[16 + 0x380000:16 + 0x680000]
    source = output / "probe.c"
    source.write_text(PROBE, encoding="ascii")
    carrier = output / "RAMTYP.py"
    build(source, output / "RAMTYP.evop", carrier, linked=True)
    run(output / "send-probe.txt", str(sender), str(bundle), str(flash),
        str(carrier), "RAMTYP", str(output / "probe.state"), "--archive")

    script = output / "LOADMOD.py"
    script.write_text("print('RAMMARK')\n", encoding="ascii")
    python_state = output / "python.state"
    run(output / "send-python.txt", str(sender), str(bundle), str(flash),
        str(script), "LOADMOD", str(python_state))
    python_screen = launch(output, "python", cli, bundle, flash, python_state,
                           "on wait=300 down down down down enter wait=300")
    if python_screen.getpixel((100, 100)) != (0, 255, 0):
        raise RuntimeError("typed Python RAM read failed")

    list_state = output / "list.state"
    run(output / "send-list.txt", str(sender), str(bundle), str(flash),
        str(LIST_FILE), "EVLST", str(list_state), "--ram-list-file")
    list_screen = launch(output, "list", cli, bundle, flash, list_state,
                         "on wait=300 down down down down enter wait=300")
    if list_screen.getpixel((100, 100)) != (0, 0, 255):
        raise RuntimeError("typed list RAM read failed")
    if flash.read_bytes()[16 + 0x380000:16 + 0x680000] != signed:
        raise RuntimeError("RAM read controls changed signed images")
    summary = {"python_ram_read": True, "list_ram_read": True,
               "small_and_unaligned_buffers_rejected": True,
               "signed_images_unchanged": True,
               "scope": "disposable OS 7.1.0.4421 emulator; no hardware write API",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
