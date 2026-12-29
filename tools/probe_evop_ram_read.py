"""Test a guarded RAM Python lookup from an EVOP App in the emulator."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_evo_program import build
from probe_evop_runner import boot, launch
from validate_archive_wrap import run


SOURCE_FLASH = ROOT / ".build/guest-resident-upgrade-lipt786_/working.flash"
PROBE = r'''
#include "evo_program.h"

static int named_ram_python(void) {
    uint8_t source[64];
    uint8_t too_small = 0x5au;
    int32_t size = evo_ram_python_source("LOADMOD", 0, 0);
    if (size < 5 || size > (int32_t)sizeof(source) ||
            evo_ram_python_source("LOADMOD", source, (uint32_t)size) != size ||
            evo_ram_python_source("MISSING", source, sizeof(source)) !=
                EVO_PROGRAM_UNAVAILABLE ||
            evo_ram_python_source("EVMOD", source, sizeof(source)) !=
                EVO_PROGRAM_UNAVAILABLE ||
            evo_ram_python_source("loadmod", source, sizeof(source)) !=
                EVO_PROGRAM_BAD_ARGUMENT ||
            evo_ram_python_source("TOOLONGNM", source, sizeof(source)) !=
                EVO_PROGRAM_BAD_ARGUMENT ||
            evo_ram_python_source("LOADMOD", &too_small, 1u) !=
                EVO_PROGRAM_BAD_ARGUMENT || too_small != 0x5au) return 0;
    return source[0] == 'p' && source[1] == 'r' && source[2] == 'i' &&
           source[3] == 'n' && source[4] == 't';
}

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0])
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      named_ram_python() ? 0x07e0u : 0xf800u);
    if (evo_key_token(event) == 0xe0c8u) return EVO_PROGRAM_EXIT;
    return EVO_PROGRAM_CONTINUE;
}
'''


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-ram-read-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(SOURCE_FLASH, flash)
    signed = flash.read_bytes()[16 + 0x380000:16 + 0x680000]
    source = output / "probe.c"
    source.write_text(PROBE, encoding="ascii")
    carrier = output / "RAMLOOK.py"
    build(source, output / "RAMLOOK.evop", carrier, linked=True)
    run(output / "send-probe.txt", str(sender), str(bundle), str(flash),
        str(carrier), "RAMLOOK", str(output / "probe.state"), "--archive")
    archived_script = output / "EVMOD.py"
    archived_script.write_text("VALUE = 42\n", encoding="ascii")
    run(output / "send-archive.txt", str(sender), str(bundle), str(flash),
        str(archived_script), "EVMOD", str(output / "archive.state"), "--archive")
    cold = boot(output, "cold", cli, bundle, flash)
    negative = launch(output, "negative", cli, bundle, flash, cold,
                      "down down down down enter wait=300")
    if negative.getpixel((100, 100)) != (255, 0, 0):
        raise RuntimeError("cold EVOP did not report absent RAM variable")
    ram_script = output / "LOADMOD.py"
    ram_script.write_text("print('RAMMARK')\n", encoding="ascii")
    state = output / "loadmod.state"
    run(output / "send-ram.txt", str(sender), str(bundle), str(flash),
        str(ram_script), "LOADMOD", str(state))
    positive = launch(output, "positive", cli, bundle, flash, state,
                      "on wait=300 down down down down enter wait=300")
    if positive.getpixel((100, 100)) != (0, 255, 0):
        raise RuntimeError("EVOP did not find the OS-managed RAM Python variable")
    if flash.read_bytes()[16 + 0x380000:16 + 0x680000] != signed:
        raise RuntimeError("guest transfer changed signed images")
    summary = {"absent_ram_variable": "red", "present_ram_variable": "green",
               "archived_and_missing_rejected": True,
               "invalid_names_and_small_buffer_rejected": True,
               "signed_images_unchanged": True,
               "scope": "guest EVOP in disposable emulator; no hardware API yet",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
