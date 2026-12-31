"""Exercise one bounded AppVar payload offset in a disposable EVOP v2 guest.

This builds a host-laid experimental runner. It never opens a physical port or
changes the calculator package.
"""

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


OFFSET = 320
PROGRAM = r'''
#include "evo_program_v2_appvar.h"

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v2)) return EVO_PROGRAM_BAD_ARGUMENT;
    uint32_t key = evo_key_token(event);
    if (key == 0xe0c8u) return EVO_PROGRAM_EXIT;
    if (event && event[0])
        evo_fill_rect(api, 0, 0, api->width, api->height, 0xffe0u);
    if (key == 0xe005u) {
        int32_t bad = 0;
        uint8_t request[4] = {64u, 1u, 0u, 0x5au};
        const evo_program_api_v2 *v2 = (const evo_program_api_v2 *)api;
        evo_program_api_v2 gated = *v2;
        gated.capabilities = EVO_V2_CAP_APPVAR_BYTE200;
        if (v2->version != EVO_PROGRAM_ABI_V2 ||
                !(v2->capabilities & EVO_V2_CAP_APPVAR_OFFSET) ||
                api->write_var || !v2->write_typed) bad = 1;
        else if (evo_write_appvar_byte_at(&gated.v1, "EzDcSave", 320u,
                                         0u, 0x5au) != EVO_PROGRAM_UNAVAILABLE) bad = 2;
        else if (evo_write_appvar_byte_at(api, "EVAVR", 320u,
                                         0u, 0x5au) != EVO_PROGRAM_BAD_ARGUMENT) bad = 3;
        else if (evo_write_appvar_byte_at(api, "EzDcSave", 31u,
                                         0u, 0x5au) != EVO_PROGRAM_BAD_ARGUMENT) bad = 4;
        else if (evo_write_appvar_byte_at(api, "EzDcSave", 492u,
                                         0u, 0x5au) != EVO_PROGRAM_BAD_ARGUMENT) bad = 5;
        else if (evo_write_appvar_byte_at(api, "EzDcSave", 320u,
                                         1u, 0x5au) != EVO_PROGRAM_UNAVAILABLE) bad = 6;
        else if (v2->write_typed("EzDcSave", EVO_RAM_VAR_APPVAR, request,
                                3u, EVO_V2_OP_APPVAR_OFFSET)
                    != EVO_PROGRAM_BAD_ARGUMENT) bad = 7;
        else if (v2->write_typed("EzDcSave", EVO_RAM_VAR_PYTHON, request,
                                4u, EVO_V2_OP_APPVAR_OFFSET)
                    != EVO_PROGRAM_BAD_ARGUMENT) bad = 8;
        else if (evo_write_appvar_byte_at(api, "EzDcSave", 320u,
                                         0u, 0x5au) != 1) bad = 9;
        else if (evo_write_appvar_byte_at(api, "EzDcSave", 320u,
                                         0u, 0x5au) != 0) bad = 10;
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      bad ? 0xf800u : 0x07e0u);
    }
    return EVO_PROGRAM_CONTINUE;
}
'''


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def offset_helper() -> str:
    helper = av.APPVAR_HELPER
    edits = (
        ("runner_write_appvar_byte200", "runner_write_appvar_byte_at"),
        ("operation != EVO_V2_OP_APPVAR_BYTE200 || size != 2u",
         "operation != EVO_V2_OP_APPVAR_OFFSET || size != 4u"),
        ("p > 0x2017fffeu", "p > 0x2017fffcu"),
        ("volatile uint8_t *current =\n        (volatile uint8_t *)(uintptr_t)(body_at + 200u);\n"
         "    const uint8_t *pair = (const uint8_t *)data;",
         "const uint8_t *pair = (const uint8_t *)data;\n"
         "    uint32_t offset = (uint32_t)pair[0] | ((uint32_t)pair[1] << 8);\n"
         "    if (offset < 32u || offset >= 492u) return EVO_PROGRAM_BAD_ARGUMENT;\n"
         "    volatile uint8_t *current =\n"
         "        (volatile uint8_t *)(uintptr_t)(body_at + offset);"),
        ("*current == pair[1]", "*current == pair[3]"),
        ("*current != pair[0]", "*current != pair[2]"),
        ("*current = pair[1]", "*current = pair[3]"),
    )
    for old, new in edits:
        if helper.count(old) != 1:
            raise RuntimeError(f"AppVar helper anchor changed: {old[:32]}")
        helper = helper.replace(old, new)
    anchor = "    uintptr_t n = (uintptr_t)name, p = (uintptr_t)data;"
    if v2.WRITE_HELPER.count(anchor) != 1:
        raise RuntimeError("v2 dispatch anchor changed")
    route = ("    if (type_id == EVO_RAM_VAR_APPVAR)\n"
             "        return runner_write_appvar_byte_at(name, type_id, data, size, operation);\n")
    return helper + v2.WRITE_HELPER.replace(anchor, route + anchor)


def main() -> dict:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    transfer = ROOT / "target/release/emu_ram_appvar_transfer.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-v2-appvar-offset-", dir=ROOT / ".build"))
    runner, meta = v2.build_runner(output, write_helper=offset_helper(),
                                   capabilities="EVO_V2_CAP_APPVAR_OFFSET")
    old_size = v8.RECORD_BYTES
    try:
        v8.RECORD_BYTES = v2.RECORD_BYTES
        flash, layout = v8.build_flash(output, runner)
    finally:
        v8.RECORD_BYTES = old_size
    signed = flash.read_bytes()[16 + 0x380000:16 + 0x680000]
    source = output / "AVOFF.c"
    source.write_text(PROGRAM, encoding="ascii")
    carrier = output / "AVOFF.py"
    build_program(source, output / "AVOFF.evop", carrier, linked=True)
    run(output / "send-probe.txt", str(sender), str(bundle), str(flash),
        str(carrier), "AVOFF", str(output / "probe.state"), "--archive")
    native = av.appvar_fixture(output)
    report = run(output / "send-appvar.txt", str(transfer), str(bundle),
                 str(flash), str(native), str(output / "appvar.state"),
                 str(output / "probe.state"))
    if "sent EzDcSave type=8 to guest RAM" not in report:
        raise RuntimeError("AppVar transfer differs")
    prior = av.export_appvar(output, "before", cli, bundle, flash,
                             output / "appvar.state", 0)
    opened = v2.step(output, "before-open", cli, bundle, flash,
                     output / "appvar.state",
                     "on down down down down enter wait=300", (255, 255, 0))
    updated = v2.step(output, "update", cli, bundle, flash, opened,
                      "down wait=300", (0, 255, 0))
    after = av.export_appvar(output, "after", cli, bundle, flash, updated, 0)
    if prior is None or after is None or [i for i, (a, b) in enumerate(zip(prior, after))
                                          if a != b] != [OFFSET] or after[OFFSET] != 0x5a:
        raise RuntimeError("AppVar update crossed offset boundary")
    home = v2.step(output, "exit", cli, bundle, flash, updated,
                   "yequ wait=300", screen_sha=HOME_SHA256)
    archived = active_payloads(flash.read_bytes())
    menu = v2.step(output, "gc-menu", cli, bundle, flash, home,
                   "2nd 0 " + "down " * 94 + "enter enter wait=300",
                   cycles=2400000000)
    if v2.screen_pixels(output / "gc-menu.png") != v2.GC_MENU_PIXELS:
        raise RuntimeError("GC confirmation differs")
    done = v2.step(output, "gc-done", cli, bundle, flash, menu,
                   "down enter wait=1000")
    if v2.gc_done_pixels(output / "gc-done.png") != v2.GC_DONE_CONTENT:
        raise RuntimeError("GC completion differs")
    home = v2.step(output, "gc-home", cli, bundle, flash, done,
                   "on wait=300", screen_sha=HOME_SHA256)
    if av.export_appvar(output, "after-gc", cli, bundle, flash, home, 0) != after:
        raise RuntimeError("GC changed RAM AppVar")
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
    v2.step(output, "missing-write", cli, bundle, flash, missing,
            "down wait=300", (255, 0, 0), resets=1)
    av.export_appvar(output, "missing-still", cli, bundle, flash,
                     output / "missing-write.state", None)
    if active_payloads(flash.read_bytes()) != archived or \
            flash.read_bytes()[16 + 0x380000:16 + 0x680000] != signed:
        raise RuntimeError("GC/Reset changed Archive payloads or signed images")
    legacy = output / "COLTOG.py"
    build_program(ROOT / "sdk/examples/color_toggle.c",
                  output / "COLTOG.evop", legacy)
    run(output / "send-legacy.txt", str(sender), str(bundle), str(flash),
        str(legacy), "COLTOG", str(output / "legacy.state"), "--archive")
    legacy_home = boot(output, "legacy-home", cli, bundle, flash)
    screen = launch(output, "legacy-open", cli, bundle, flash,
                    legacy_home, "down down down down enter wait=300")
    if screen.getpixel((10, 10)) != (0, 0, 165) or \
            screen.getpixel((150, 80)) != (0, 255, 255):
        raise RuntimeError("v1 Color Toggle no longer opens")
    launch(output, "legacy-exit", cli, bundle, flash,
           output / "legacy-open.state", "yequ wait=300")
    if digest((output / "legacy-exit.png").read_bytes()) != HOME_SHA256:
        raise RuntimeError("v1 Color Toggle no longer exits")
    summary = {**layout, **meta,
               "offset": OFFSET, "changed_byte": 0x5a,
               "negative_controls": True, "native_export_exact_diff": True,
               "appvar_survived_gc": True, "reset_ram_removed_appvar": True,
               "missing_appvar_refused": True, "v1_guest_compatible": True,
               "signed_images_unchanged": True,
               "active_archive_payloads_unchanged": True,
               "scope": "host-laid experimental 12 KiB runner; emulator only",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    main()
