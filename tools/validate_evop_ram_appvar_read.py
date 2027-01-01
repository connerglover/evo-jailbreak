"""Read a known RAM AppVar through EVOP in disposable OS 7.1 emulation."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT, audit
from build_evo_program import build as build_program
from probe_evop_runner import boot, launch
from validate_archive_wrap import HOME_SHA256, run
from validate_evop_ram_list_replace_general import active_payloads
from validate_ram_reset_menu import SCREENS
import validate_evop_runner_read_var_capacity as v8
import validate_evop_v2_appvar_byte as av
import validate_evop_v2_write_var as v2


PROGRAM = r'''
#include "evo_ram_appvar_read.h"

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1)) return EVO_PROGRAM_BAD_ARGUMENT;
    uint32_t key = evo_key_token(event);
    if (key == 0xe0c8u) return EVO_PROGRAM_EXIT;
    if (event && event[0])
        evo_fill_rect(api, 0, 0, api->width, api->height, 0xffe0u);
    if (key == 0xe005u) {
        uint8_t data[EVO_RAM_EZDC_SAVE_BYTES];
        uint8_t sentinel = 0x5au;
        uint32_t bad = 0u;
        if (evo_ram_read_ezdc_save("EzDcSave", 0, 0) != 492) bad = 1u;
        if (evo_ram_read_ezdc_save("EzDcSave", &sentinel, 1) !=
                EVO_PROGRAM_BAD_ARGUMENT || sentinel != 0x5au) bad = 2u;
        if (evo_ram_read_ezdc_save("EVAVR", data, sizeof(data)) !=
                EVO_PROGRAM_BAD_ARGUMENT) bad = 3u;
        if (evo_ram_read_ezdc_save("EzDcSave", data, sizeof(data)) != 492) bad = 4u;
        static const uint8_t header[32] = {
            0x08,0x45,0x5a,0x44,0x01,0x00,0x00,0x00,
            0xe8,0x01,0x00,0x00,0x18,0x00,0x00,0x00,
            0xd0,0x01,0x00,0x00,0x00,0x00,0x00,0x00,
            0x00,0x00,0x00,0x00,0x00,0x02,0x00,0x00
        };
        if (!bad) for (uint32_t i = 0; i < 492u; ++i)
            if (data[i] != (i < 32u ? header[i] : 0u)) bad = 5u;
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      bad ? (uint16_t)(0xf800u | bad) : 0x07e0u);
    }
    if (key == 0xe004u) {
        int ok = evo_ram_read_ezdc_save("EzDcSave", 0, 0) ==
                 EVO_PROGRAM_UNAVAILABLE;
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      ok ? 0x001fu : 0xf800u);
    }
    return EVO_PROGRAM_CONTINUE;
}
'''


def main() -> dict:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    transfer = ROOT / "target/release/emu_ram_appvar_transfer.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-ram-appvar-read-", dir=ROOT / ".build"))
    runner, meta = v2.build_runner(output)
    old_size = v8.RECORD_BYTES
    try:
        v8.RECORD_BYTES = v2.RECORD_BYTES
        flash, layout = v8.build_flash(output, runner)
    finally:
        v8.RECORD_BYTES = old_size
    signed = flash.read_bytes()[16 + 0x380000:16 + 0x680000]
    source = output / "AVREAD.c"
    source.write_text(PROGRAM, encoding="ascii")
    carrier = output / "AVREAD.py"
    build_program(source, output / "AVREAD.evop", carrier, linked=True)
    run(output / "send-program.txt", str(sender), str(bundle), str(flash),
        str(carrier), "AVREAD", str(output / "program.state"), "--archive")
    native = av.appvar_fixture(output)
    report = run(output / "send-appvar.txt", str(transfer), str(bundle),
                 str(flash), str(native), str(output / "appvar.state"),
                 str(output / "program.state"))
    if "sent EzDcSave type=8 to guest RAM" not in report:
        raise RuntimeError("RAM AppVar transfer differs")
    exported = av.export_appvar(output, "before", cli, bundle, flash,
                                output / "appvar.state", 0)
    opened = v2.step(output, "open", cli, bundle, flash,
                     output / "appvar.state",
                     "on down down down down enter wait=300", (255, 255, 0))
    checked = v2.step(output, "read", cli, bundle, flash, opened,
                      "down wait=300", (0, 255, 0))
    if av.export_appvar(output, "after-read", cli, bundle, flash, checked, 0) != exported:
        raise RuntimeError("read altered native RAM AppVar export")
    home = v2.step(output, "exit", cli, bundle, flash, checked,
                   "yequ wait=300", screen_sha=HOME_SHA256)
    archived = active_payloads(flash.read_bytes())
    menu = v2.step(output, "gc-menu", cli, bundle, flash, home,
                   "2nd 0 " + "down " * 94 + "enter enter wait=300",
                   cycles=2400000000)
    if v2.screen_pixels(output / "gc-menu.png") != v2.GC_MENU_PIXELS:
        raise RuntimeError("GarbageCollect confirmation differs")
    done = v2.step(output, "gc-done", cli, bundle, flash, menu,
                   "down enter wait=1000")
    if v2.gc_done_pixels(output / "gc-done.png") != v2.GC_DONE_CONTENT:
        raise RuntimeError("GarbageCollect completion differs")
    home = v2.step(output, "gc-home", cli, bundle, flash, done,
                   "on wait=300", screen_sha=HOME_SHA256)
    if av.export_appvar(output, "after-gc", cli, bundle, flash, home, 0) != exported:
        raise RuntimeError("GarbageCollect changed RAM AppVar")
    opened = v2.step(output, "post-gc-open", cli, bundle, flash, home,
                     "down down down down enter wait=300", (255, 255, 0))
    checked = v2.step(output, "post-gc-read", cli, bundle, flash, opened,
                      "down wait=300", (0, 255, 0))
    home = v2.step(output, "post-gc-exit", cli, bundle, flash, checked,
                   "yequ wait=300", screen_sha=HOME_SHA256)
    for label, keys, resets, expected in (
        ("reset-memory", "2nd toggle wait=500", 0, SCREENS["memory"]),
        ("reset-menu", "7 wait=500", 0, SCREENS["reset_menu"]),
        ("reset-confirm", "1 wait=500", 0, SCREENS["confirm"]),
        ("reset-cleared", "2 wait=1000", 1, SCREENS["cleared"]),
        ("reset-home", "enter wait=300", 1, HOME_SHA256),
    ):
        home = v2.step(output, label, cli, bundle, flash, home, keys,
                       resets=resets, screen_sha=expected)
    av.export_appvar(output, "after-reset", cli, bundle, flash, home, None)
    missing = v2.step(output, "missing-open", cli, bundle, flash, home,
                      "down down down down enter wait=300", (255, 255, 0), resets=1)
    v2.step(output, "missing-read", cli, bundle, flash, missing,
            "up wait=300", (0, 0, 255), resets=1)
    if active_payloads(flash.read_bytes()) != archived or \
            flash.read_bytes()[16 + 0x380000:16 + 0x680000] != signed:
        raise RuntimeError("read lifecycle changed Archive or signed images")
    summary = {**layout, **meta,
               "scope": "host-laid experimental runner and guest read; emulator only",
               "native_export_matches_guest_read": True,
               "short_buffer_and_wrong_name_refused": True,
               "read_after_gc": True,
               "missing_after_reset_refused": True,
               "active_archive_and_signed_unchanged": True,
               "output": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    main()
