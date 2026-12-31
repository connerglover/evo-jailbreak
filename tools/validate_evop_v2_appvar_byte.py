"""Emulator-only EVOP v2 RAM AppVar byte replacement lifecycle."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

import cbor2

from audit_launcher_registry import ROOT, audit
from build_evo_program import build as build_program
from package_resident_bundle_transfer import load_client
from probe_evop_runner import boot, launch
from validate_archive_wrap import HOME_SHA256, run
from validate_evop_ram_list_replace_general import active_payloads
from validate_ram_reset_menu import SCREENS
import validate_evop_runner_read_var_capacity as v8
import validate_evop_v2_write_var as v2


CAPABILITIES = "3u"
APPVAR_HELPER = r'''
#define EVO_RAM_VAR_APPVAR 8u
#define EVO_V2_OP_APPVAR_BYTE200 2u

__attribute__((used, noinline))
static int32_t runner_write_appvar_byte200(const char *name, uint32_t type_id,
                                            const void *data, uint32_t size,
                                            uint32_t operation) {
    uintptr_t n = (uintptr_t)name, p = (uintptr_t)data;
    if (!name || !data || type_id != EVO_RAM_VAR_APPVAR ||
            operation != EVO_V2_OP_APPVAR_BYTE200 || size != 2u ||
            n < 0x20000000u || n > 0x2017fff7u ||
            p < 0x20000000u || p > 0x2017fffeu)
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (name[0] != 'E' || name[1] != 'z' || name[2] != 'D' ||
            name[3] != 'c' || name[4] != 'S' || name[5] != 'a' ||
            name[6] != 'v' || name[7] != 'e' || name[8] != 0)
        return EVO_PROGRAM_BAD_ARGUMENT;
#define APP_MATCH(named) ((named)[0] == 0xe804u && \
    (named)[1] == 0x007au && (named)[2] == 0xe803u && \
    (named)[3] == 0x0063u && (named)[4] == 0xe812u && \
    (named)[5] == 0x0061u && (named)[6] == 0x0076u && \
    (named)[7] == 0x0065u)
    uint32_t cursor = 0x00ffffd4u;
    for (uint32_t index = 0; index < 2048u &&
            cursor >= 0x00680000u + 44u; ++index) {
        const uint32_t *header = (const uint32_t *)(uintptr_t)cursor;
        if (header[0] != 0x23455432u) {
            if (header[0] != 0xffffffffu)
                return EVO_PROGRAM_UNAVAILABLE;
            break;
        }
        uint32_t length = header[4];
        if (!length || length > cursor - 0x00680000u - 44u)
            return EVO_PROGRAM_UNAVAILABLE;
        uint32_t padded = (length + 3u) & ~3u;
        if (padded > cursor - 0x00680000u - 44u)
            return EVO_PROGRAM_UNAVAILABLE;
        const uint16_t *named = (const uint16_t *)(uintptr_t)(cursor + 28u);
        if (((const uint8_t *)header)[4] == 255u && APP_MATCH(named))
            return EVO_PROGRAM_UNAVAILABLE;
        cursor -= padded + 44u;
    }
    if (*(volatile uint32_t *)0x00382504u != 0xf0002500u ||
            *(volatile uint32_t *)0x00384a5cu != 0xb08db5f0u)
        return EVO_PROGRAM_UNAVAILABLE;
    uint32_t manager_at = *(volatile uint32_t *)0x00392aa0u;
    if (manager_at < 0x20000000u || manager_at > 0x2017ffc0u ||
            (manager_at & 3u)) return EVO_PROGRAM_UNAVAILABLE;
    const volatile uint32_t *manager =
        (const volatile uint32_t *)(uintptr_t)manager_at;
    uint32_t start = manager[12], end = manager[11];
    if (start < 0x20100004u || end > 0x20180000u || start >= end ||
            end - start > 4096u || ((start | end) & 3u))
        return EVO_PROGRAM_UNAVAILABLE;
    uint32_t found = 0u;
    for (uint32_t slot = start + 4u; slot < end; slot += 4u) {
        uint32_t at = *(volatile uint32_t *)(uintptr_t)slot;
        if (at < 0x20100000u || at > 0x2017ffd0u || (at & 3u)) continue;
        const volatile uint32_t *meta =
            (const volatile uint32_t *)(uintptr_t)at;
        if (meta[1] != 0u || meta[4] != slot - 4u) continue;
        const volatile uint16_t *named =
            (const volatile uint16_t *)(uintptr_t)(at + 24u);
        if (APP_MATCH(named)) {
            if (meta[0] != 0x0a11u || meta[2] != 0x802u)
                return EVO_PROGRAM_UNAVAILABLE;
            if (found) return EVO_PROGRAM_UNAVAILABLE;
            found = slot;
        }
    }
    if (!found) return EVO_PROGRAM_UNAVAILABLE;
    uint32_t body_at = *(volatile uint32_t *)(uintptr_t)(found - 4u);
    if (body_at < 0x20100000u || body_at > 0x2017fe00u ||
            (body_at & 3u)) return EVO_PROGRAM_UNAVAILABLE;
    const volatile uint32_t *body =
        (const volatile uint32_t *)(uintptr_t)body_at;
    if (body[0] != 0x445a4508u || body[1] != 1u ||
            body[2] != 488u || body[3] != 24u || body[4] != 464u)
        return EVO_PROGRAM_UNAVAILABLE;
    volatile uint8_t *current =
        (volatile uint8_t *)(uintptr_t)(body_at + 200u);
    const uint8_t *pair = (const uint8_t *)data;
    if (*current == pair[1]) return 0;
    if (*current != pair[0]) return EVO_PROGRAM_UNAVAILABLE;
    *current = pair[1];
    return 1;
}
'''

PROGRAM = r'''
#include "evo_program_v2_appvar.h"

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v2)) return EVO_PROGRAM_BAD_ARGUMENT;
    if (evo_key_token(event) == 0xe0c8u) return EVO_PROGRAM_EXIT;
    if (event && event[0]) {
        evo_fill_rect(api, 0, 0, api->width, api->height, 0xffe0u);
    }
    if (evo_key_token(event) == 0xe005u) {
        const uint8_t pair[2] = {0u, 0x5au};
        const uint8_t wrong[2] = {1u, 0x5au};
        int32_t bad = 0;
        const evo_program_api_v2 *v2 = (const evo_program_api_v2 *)api;
        evo_program_api_v2 no_appvar = *v2;
        no_appvar.capabilities &= ~EVO_V2_CAP_APPVAR_BYTE200;
        if (v2->version != EVO_PROGRAM_ABI_V2 ||
                !(v2->capabilities & EVO_V2_CAP_APPVAR_BYTE200) ||
                api->write_var || !v2->write_typed) bad = 1;
        else if (evo_write_appvar_byte200(&no_appvar.v1, "EzDcSave", pair)
                    != EVO_PROGRAM_UNAVAILABLE) bad = 9;
        else if (evo_write_appvar_byte200(api, "EzDcSave", wrong)
                    != EVO_PROGRAM_UNAVAILABLE) bad = 2;
        else if (evo_write_appvar_byte200(api, "EVAVR", pair)
                    != EVO_PROGRAM_BAD_ARGUMENT) bad = 3;
        else if (v2->write_typed("EzDcSave", EVO_RAM_VAR_PYTHON,
                                 pair, 2u, EVO_V2_OP_APPVAR_BYTE200)
                    != EVO_PROGRAM_BAD_ARGUMENT) bad = 4;
        else if (v2->write_typed("EzDcSave", EVO_RAM_VAR_APPVAR,
                                 pair, 1u, EVO_V2_OP_APPVAR_BYTE200)
                    != EVO_PROGRAM_BAD_ARGUMENT) bad = 5;
        else if (v2->write_typed("EzDcSave", EVO_RAM_VAR_APPVAR,
                                 pair, 2u, 99u)
                    != EVO_PROGRAM_BAD_ARGUMENT) bad = 6;
        else if (evo_write_appvar_byte200(api, "EzDcSave", pair) != 1) bad = 7;
        else if (evo_write_appvar_byte200(api, "EzDcSave", pair) != 0) bad = 8;
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      bad ? 0xf800u : 0x07e0u);
    }
    return EVO_PROGRAM_CONTINUE;
}
'''


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def appvar_fixture(output: Path) -> Path:
    # A format-valid, zero-filled EasyData AppVar; no user variable bytes.
    header = bytes.fromhex(
        "08455a4401000000e801000018000000d0010000000000000000000000020000")
    data = header + bytes(492 - len(header))
    tokens = bytes.fromhex("04e87a0003e8630012e8610076006500")
    payload = {"metaData": {"type": 8, "version": 1, "flags": 0,
                            "name": tokens},
               "version": 1, "size": len(data), "data": data}
    path = output / "EzDcSave.8xv2"
    path.write_bytes(cbor2.dumps(payload))
    return path


def export_appvar(output: Path, label: str, cli: Path, bundle: Path,
                  flash: Path, state: Path, expected: int | None) -> bytes | None:
    client = load_client()
    directory = output / f"{label}-directory.cbor"
    run(output / f"{label}-directory.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(state),
        "--usb-get", "hh01/inf/res?name=directory&gotohome=1",
        "--usb-out", str(directory))
    rows = client.cbor_loads(directory.read_bytes())["data"]
    found = [row for row in rows if client.directory_display_name(row) == "EzDcSave"]
    if expected is None:
        if found:
            raise RuntimeError(f"{label}: Reset RAM retained AppVar")
        return None
    if len(found) != 1:
        raise RuntimeError(f"{label}: RAM AppVar missing or duplicated")
    native = output / f"{label}.cbor"
    run(output / f"{label}-export.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(state),
        "--usb-get", "hh01/xfr/" + client.variable_resource_name(found[0]),
        "--usb-out", str(native))
    actual = client.cbor_loads(native.read_bytes())
    if actual["metaData"]["type"] != 8 or actual["metaData"]["flags"] != 0:
        raise RuntimeError(f"{label}: object is not a RAM AppVar")
    data = actual["data"]
    if len(data) != 492 or data[200] != expected:
        raise RuntimeError(f"{label}: AppVar byte differs")
    return data


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    transfer = ROOT / "target/release/emu_ram_appvar_transfer.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-v2-appvar-", dir=ROOT / ".build"))
    helper = APPVAR_HELPER + v2.WRITE_HELPER.replace(
        "    uintptr_t n = (uintptr_t)name, p = (uintptr_t)data;",
        "    if (type_id == EVO_RAM_VAR_APPVAR)\n"
        "        return runner_write_appvar_byte200(name, type_id, data, size, operation);\n"
        "    uintptr_t n = (uintptr_t)name, p = (uintptr_t)data;")
    if helper.count("return runner_write_appvar_byte200") != 1:
        raise RuntimeError("v2 write dispatch injection differs")
    runner, runner_meta = v2.build_runner(output, write_helper=helper,
                                           capabilities=CAPABILITIES)
    previous_size = v8.RECORD_BYTES
    try:
        v8.RECORD_BYTES = v2.RECORD_BYTES
        flash, layout = v8.build_flash(output, runner)
    finally:
        v8.RECORD_BYTES = previous_size
    before_signed = flash.read_bytes()[16 + 0x380000:16 + 0x680000]
    source = output / "appvar-probe.c"
    source.write_text(PROGRAM, encoding="ascii")
    carrier = output / "AVPROB.py"
    build_program(source, output / "AVPROB.evop", carrier, linked=True)
    run(output / "send-probe.txt", str(sender), str(bundle), str(flash),
        str(carrier), "AVPROB", str(output / "probe.state"), "--archive")
    native = appvar_fixture(output)
    report = run(output / "send-appvar.txt", str(transfer), str(bundle),
                 str(flash), str(native), str(output / "appvar.state"),
                 str(output / "probe.state"))
    if "sent EzDcSave type=8 to guest RAM" not in report:
        raise RuntimeError("native RAM AppVar transfer differs")
    prior = export_appvar(output, "before", cli, bundle, flash,
                          output / "appvar.state", 0)
    opened = v2.step(output, "before-open", cli, bundle, flash,
                     output / "appvar.state",
                     "on down down down down enter wait=300", (255, 255, 0))
    updated = v2.step(output, "update", cli, bundle, flash, opened,
                      "down wait=300", (0, 255, 0))
    after = export_appvar(output, "after", cli, bundle, flash, updated, 0x5a)
    if prior is None or after is None or len(prior) != len(after) or \
            [i for i, (a, b) in enumerate(zip(prior, after)) if a != b] != [200]:
        raise RuntimeError("AppVar update changed more than byte 200")
    home = v2.step(output, "exit", cli, bundle, flash, updated,
                   "yequ wait=300", screen_sha=HOME_SHA256)
    archived_payloads = active_payloads(flash.read_bytes())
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
    if export_appvar(output, "after-gc", cli, bundle, flash, home, 0x5a) != after:
        raise RuntimeError("GC changed RAM AppVar")
    reset_stages = (
        ("reset-memory", "2nd toggle wait=500", 0, SCREENS["memory"]),
        ("reset-menu", "7 wait=500", 0, SCREENS["reset_menu"]),
        ("reset-confirm", "1 wait=500", 0, SCREENS["confirm"]),
        ("reset-cleared", "2 wait=1000", 1, SCREENS["cleared"]),
        ("reset-home", "enter wait=300", 1, HOME_SHA256),
    )
    for label, keys, resets, expected_screen in reset_stages:
        home = v2.step(output, label, cli, bundle, flash, home, keys,
                       resets=resets, screen_sha=expected_screen)
    export_appvar(output, "after-reset", cli, bundle, flash, home, None)
    missing = v2.step(output, "missing-open", cli, bundle, flash, home,
                      "down down down down enter wait=300", (255, 255, 0),
                      resets=1)
    v2.step(output, "missing-write", cli, bundle, flash, missing,
            "down wait=300", (255, 0, 0), resets=1)
    export_appvar(output, "missing-still", cli, bundle, flash,
                  output / "missing-write.state", None)
    if active_payloads(flash.read_bytes()) != archived_payloads:
        raise RuntimeError("GC or Reset changed active Archive payloads")
    if flash.read_bytes()[16 + 0x380000:16 + 0x680000] != before_signed:
        raise RuntimeError("AppVar lifecycle changed signed images")
    legacy = output / "COLTOG.py"
    build_program(ROOT / "sdk/examples/color_toggle.c",
                  output / "COLTOG.evop", legacy)
    run(output / "send-legacy.txt", str(sender), str(bundle), str(flash),
        str(legacy), "COLTOG", str(output / "legacy.state"), "--archive")
    legacy_home = boot(output, "legacy-home", cli, bundle, flash)
    screen = launch(output, "legacy-open", cli, bundle, flash,
                    legacy_home, "down down down down enter wait=300")
    if (screen.getpixel((10, 10)) != (0, 0, 165) or
            screen.getpixel((150, 80)) != (0, 255, 255)):
        raise RuntimeError("v1 Color Toggle no longer opens")
    launch(output, "legacy-exit", cli, bundle, flash,
           output / "legacy-open.state", "yequ wait=300")
    if digest((output / "legacy-exit.png").read_bytes()) != HOME_SHA256:
        raise RuntimeError("v1 Color Toggle no longer exits")
    summary = {**layout, **runner_meta,
               "synthetic_ram_appvar_transfer": True,
               "appvar_byte200_guarded_update": True,
               "negative_controls": True,
               "appvar_survived_gc": True,
               "reset_ram_removed_appvar": True,
               "missing_appvar_update_refused": True,
               "v1_color_toggle_open_and_exit": True,
               "signed_images_unchanged": True,
               "active_archive_payloads_unchanged": True,
               "scope": "host-laid 12 KiB runner, disposable emulator only",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
