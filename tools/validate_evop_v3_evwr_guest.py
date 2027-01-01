"""Disposable EVOP v3 EVWR List/AppVar compare-and-write guest control."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

import cbor2

from audit_launcher_registry import ROOT, audit
from build_evo_program import build as build_program
from build_evop_v3_evwr_guest import build as build_runner, build_flash
from evo_var_write_contract import (ABSENT, APPVAR, CREATE_LIST, EXACT, LIST,
                                    REPLACE_APPVAR_ONE, REPLACE_LIST_ONE, Request)
from probe_evop_runner import boot
from validate_archive_wrap import HOME_SHA256, run
from validate_evop_ram_list_replace_general import active_payloads
from validate_ram_reset_menu import SCREENS
import validate_evop_runner_read_var_capacity as v8
import validate_evop_v2_write_var as v2
import validate_evop_v2_appvar_byte as av


def sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def c_array(name: str, value: bytes) -> str:
    rows = [", ".join(f"0x{byte:02x}" for byte in value[i:i + 16])
            for i in range(0, len(value), 16)]
    return (f"static const uint8_t {name}[] __attribute__((aligned(4))) = {{\n"
            + ",\n".join("    " + row for row in rows) + "\n};\n")


def probe_source(appvar: bytes) -> str:
    updated = bytearray(appvar)
    updated[200] = 0x5a
    stale_old = bytearray(appvar)
    stale_new = bytearray(updated)
    stale_old[300] = stale_new[300] = 1
    requests = {
        "list_good": Request(REPLACE_LIST_ONE, LIST, "EVNEW", EXACT,
                             b"\x2a\0", b"\x63\0", 0).encode(),
        "list_stale": Request(REPLACE_LIST_ONE, LIST, "EVNEW", EXACT,
                              b"\x29\0", b"\x63\0", 0).encode(),
        "app_good": Request(REPLACE_APPVAR_ONE, APPVAR, "EzDcSave", EXACT,
                            appvar, bytes(updated), 200).encode(),
        "app_stale": Request(REPLACE_APPVAR_ONE, APPVAR, "EzDcSave", EXACT,
                             bytes(stale_old), bytes(stale_new), 200).encode(),
        "create": Request(CREATE_LIST, LIST, "EVNEW", ABSENT,
                          b"", b"\x2a\0", 0).encode(),
    }
    malformed = bytearray(requests["list_good"])
    malformed[29] = 1  # Reserved byte.
    requests["bad_reserved"] = bytes(malformed)
    arrays = "\n".join(c_array(name, raw) for name, raw in requests.items())
    return '''#include "evo_program_v3.h"
#include "evo_ram_list.h"
''' + arrays + r'''
static const uint16_t initial[1] = {42u};

static int32_t read_one(const evo_program_api_v1 *api) {
    uint16_t tokens[5];
    if (evo_read_var(api, "L:EVNEW", tokens, sizeof(tokens)) != 10)
        return EVO_PROGRAM_UNAVAILABLE;
    if (tokens[0] != 0xe5u || tokens[2] != 1u ||
            tokens[3] != 31u || tokens[4] != 0xd9u)
        return EVO_PROGRAM_UNAVAILABLE;
    return tokens[1];
}

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1)) return EVO_PROGRAM_BAD_ARGUMENT;
    int32_t value = read_one(api);
    uint16_t key = evo_key_token(event);
    if (key == 0xe004u && value == EVO_PROGRAM_UNAVAILABLE) {
        if (evo_ram_create_small_int_list("EVNEW", initial, 1u) == 1)
            return EVO_PROGRAM_EXIT;
    }
    if (key == 0xe005u || key == 0xe0c8u) {
        int32_t bad = 0;
        const evo_program_api_v3 *v3 = (const evo_program_api_v3 *)api;
        if (api->size < sizeof(*v3) || v3->version != EVO_PROGRAM_ABI_V3 ||
                v3->capabilities != 3u || !v3->write_request ||
                api->write_var != 0 || v3->v2.write_typed != 0)
            bad = 1;
        else if (key == 0xe005u) {
            if (evo_write_request_v3(
                    (const evo_program_api_v1 *)(uintptr_t)1u,
                    list_good, sizeof(list_good)) !=
                    EVO_PROGRAM_UNAVAILABLE || read_one(api) != 42)
                bad = 10;
            else if (evo_write_request_v3(api, (const void *)(uintptr_t)1u,
                                      sizeof(list_good)) !=
                    EVO_PROGRAM_BAD_ARGUMENT || read_one(api) != 42)
                bad = 8;
            else if (evo_write_request_v3(api, list_good + 1u,
                                           sizeof(list_good) - 1u) !=
                    EVO_PROGRAM_BAD_ARGUMENT || read_one(api) != 42)
                bad = 9;
            else if (evo_write_request_v3(api, list_stale, sizeof(list_stale)) !=
                    EVO_PROGRAM_UNAVAILABLE || read_one(api) != 42)
                bad = 2;
            else if (evo_write_request_v3(api, app_stale, sizeof(app_stale)) !=
                    EVO_PROGRAM_UNAVAILABLE || read_one(api) != 42)
                bad = 3;
            else if (evo_write_request_v3(api, bad_reserved,
                                          sizeof(bad_reserved)) !=
                    EVO_PROGRAM_BAD_ARGUMENT || read_one(api) != 42)
                bad = 4;
            else if (evo_write_request_v3(api, create, sizeof(create)) !=
                    EVO_PROGRAM_BAD_ARGUMENT || read_one(api) != 42)
                bad = 5;
        } else {
            if (evo_write_request_v3(api, list_good, sizeof(list_good)) != 1 ||
                    evo_write_request_v3(api, list_good, sizeof(list_good)) != 0 ||
                    read_one(api) != 99)
                bad = 6;
            else if (evo_write_request_v3(api, app_good, sizeof(app_good)) != 1 ||
                     evo_write_request_v3(api, app_good, sizeof(app_good)) != 0)
                bad = 7;
        }
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      bad ? 0xf800u : key == 0xe005u ? 0x001fu : 0x07e0u);
        if (key == 0xe0c8u) return EVO_PROGRAM_EXIT;
    }
    if (key != 0xe005u && key != 0xe0c8u)
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      value == 42 ? 0x001fu :
                      value == 99 ? 0x07e0u : 0xffe0u);
    return EVO_PROGRAM_CONTINUE;
}
'''


def main() -> dict:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    transfer = ROOT / "target/release/emu_ram_appvar_transfer.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-v3-evwr-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    runner, runner_meta = build_runner(output / "runner")
    flash, _ = build_flash(output, runner)
    signed = flash.read_bytes()[16 + 0x380000:16 + 0x680000]
    native = av.appvar_fixture(output)
    expected_app = cbor2.loads(native.read_bytes())["data"]
    source = output / "EVWRP.c"
    source.write_text(probe_source(expected_app), encoding="ascii")
    carrier = output / "EVWRP.py"
    build_program(source, output / "EVWRP.evop", carrier, linked=True)
    run(output / "send-probe.txt", str(sender), str(bundle), str(flash),
        str(carrier), "EVWRP", str(output / "probe.state"), "--archive")
    report = run(output / "send-appvar.txt", str(transfer), str(bundle),
                 str(flash), str(native), str(output / "appvar.state"),
                 str(output / "probe.state"))
    if "sent EzDcSave type=8 to guest RAM" not in report:
        raise RuntimeError("RAM AppVar transfer differs")
    before_app = av.export_appvar(output, "before", cli, bundle, flash,
                                  output / "appvar.state", 0)
    if before_app != expected_app:
        raise RuntimeError("RAM AppVar input differs")
    opened = v2.step(output, "before-create", cli, bundle, flash,
                     output / "appvar.state",
                     "on down down down down enter wait=300", (255, 255, 0))
    created = v2.step(output, "create", cli, bundle, flash, opened,
                      "up wait=300", screen_sha=HOME_SHA256)
    initial_list = v2.export_list(output, "created", cli, bundle, flash, created)
    if initial_list != bytes.fromhex("e5002a0001001f00d90000"):
        raise RuntimeError("RAM List input differs")
    opened = v2.step(output, "before-refusal", cli, bundle, flash, created,
                     "down down down down enter wait=300", (0, 0, 255))
    refused = v2.step(output, "refusal", cli, bundle, flash, opened,
                      "down wait=300", (0, 0, 255))
    if (v2.export_list(output, "refused", cli, bundle, flash, refused) != initial_list or
            av.export_appvar(output, "refused-app", cli, bundle, flash,
                             refused, 0) != expected_app):
        raise RuntimeError("refused EVWR request changed RAM")
    updated = v2.step(output, "update", cli, bundle, flash, refused,
                      "yequ wait=300", screen_sha=HOME_SHA256)
    after_list = v2.export_list(output, "after", cli, bundle, flash, updated)
    after_app = av.export_appvar(output, "after-app", cli, bundle, flash,
                                 updated, 0x5a)
    if (after_list != bytes.fromhex("e500630001001f00d90000") or
            after_app is None or
            [i for i, (a, b) in enumerate(zip(before_app, after_app)) if a != b]
            != [200]):
        raise RuntimeError("EVWR changed more than one scalar per object")
    archive = active_payloads(flash.read_bytes())
    menu = v2.step(output, "gc-menu", cli, bundle, flash, updated,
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
    if (v2.export_list(output, "after-gc", cli, bundle, flash, home) != after_list or
            av.export_appvar(output, "after-gc-app", cli, bundle, flash,
                             home, 0x5a) != after_app):
        raise RuntimeError("GC changed RAM values")
    for label, keys, resets, expected in (
            ("reset-memory", "2nd toggle wait=500", 0, SCREENS["memory"]),
            ("reset-menu", "7 wait=500", 0, SCREENS["reset_menu"]),
            ("reset-confirm", "1 wait=500", 0, SCREENS["confirm"]),
            ("reset-cleared", "2 wait=1000", 1, SCREENS["cleared"]),
            ("reset-home", "enter wait=300", 1, HOME_SHA256)):
        home = v2.step(output, label, cli, bundle, flash, home, keys,
                       resets=resets, screen_sha=expected)
    av.export_appvar(output, "after-reset-app", cli, bundle, flash, home, None)
    v2.count_list(output, "after-reset-list", cli, bundle, flash, home, 0)
    if (active_payloads(flash.read_bytes()) != archive or
            flash.read_bytes()[16 + 0x380000:16 + 0x680000] != signed):
        raise RuntimeError("EVWR lifecycle changed Archive or signed images")
    result = {"scope": "guest-only EVOP v3 EVWR two-scalar RAM write prototype",
              "runner": runner_meta, "list_before_after": [42, 99],
              "appvar_changed_offset": 200, "refusals_no_write": True,
              "list_appvar_native_exports": True, "gc_preserved_ram": True,
              "reset_removed_ram": True, "archive_unchanged": True,
              "signed_unchanged": True, "hardware": False,
              "output": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2), flush=True)
    return result


if __name__ == "__main__":
    main()
