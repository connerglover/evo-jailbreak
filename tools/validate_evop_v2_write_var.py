"""Exercise a bounded EVOP v2 RAM-list write on disposable emulator flash.

The v2 runner is host laid out for this experiment. No current package or
physical calculator is modified.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

from PIL import Image

from audit_launcher_registry import ROOT, audit
from build import compile_payload
from build_evo_program import build as build_program
from package_resident_bundle_transfer import load_client
from probe_evop_runner import boot, launch
from probe_evop_archive_record import GC_MENU_PIXELS, screen_pixels
from validate_archive_wrap import HOME_SHA256, run
from validate_evop_ram_list_replace_general import active_payloads, gc_done_pixels, GC_DONE_CONTENT
from validate_ram_reset_menu import SCREENS
import validate_evop_runner_read_var_capacity as v8


RECORD_BYTES = 12288
V2_STATE_RAM = 0x20164000
V2_API_RAM = 0x20164100
WRITE_HELPER = r'''
__attribute__((used, noinline))
static int32_t runner_write_list1(const char *name, uint32_t type_id,
                                  const void *data, uint32_t size,
                                  uint32_t operation) {
    uintptr_t n = (uintptr_t)name, p = (uintptr_t)data;
    if (!name || !data || type_id != EVO_RAM_VAR_LIST ||
            operation != EVO_V2_OP_REPLACE_EXPECTED || size != 4u ||
            n < 0x20000000u || n > 0x2017fffau ||
            p < 0x20000000u || p > 0x2017fffcu || (p & 1u))
        return EVO_PROGRAM_BAD_ARGUMENT;
    for (uint32_t at = 0; at < 5u; ++at)
        if (name[at] < 'A' || name[at] > 'Z')
            return EVO_PROGRAM_BAD_ARGUMENT;
    if (name[5] != 0) return EVO_PROGRAM_BAD_ARGUMENT;
    const uint16_t *pair = (const uint16_t *)data;
    uint16_t expected = pair[0], replacement = pair[1];
    if (expected > 999u || replacement > 999u ||
            (expected == 0u) != (replacement == 0u))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (evo_archive_info(name, 0) >= 0) return EVO_PROGRAM_UNAVAILABLE;
    return evo_ram_list_replace_small_ints(name, &expected, &replacement, 1u);
}
'''
PROGRAM = r'''
#include "evo_program_v2_appvar.h"

static const uint16_t initial[1] = {42u};

static int32_t route_probe(const char *name, uint32_t type_id,
                           const void *data, uint32_t size,
                           uint32_t operation) {
    (void)name; (void)type_id; (void)data; (void)size; (void)operation;
    return 77;
}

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
    if (event && (event[0] || evo_key_token(event) == 0xe005u ||
                  evo_key_token(event) == 0xe0c8u)) {
        int32_t failure = 0;
        const evo_program_api_v2 *v2 = (const evo_program_api_v2 *)api;
        if (api->size < sizeof(*v2) || v2->version != EVO_PROGRAM_ABI_V2 ||
                !(v2->capabilities & EVO_V2_CAP_LIST_REPLACE1) ||
                api->write_var != 0 || !v2->write_typed) failure = 1;
        if (failure == 0 && value == 42 && evo_key_token(event) == 0xe005u) {
            uint16_t wrong[2] = {41u, 99u};
            uint16_t pair[2] = {42u, 99u};
            uint16_t shape[2] = {0u, 99u};
            if (evo_write_typed_v2(api, "EVNEW", EVO_RAM_VAR_LIST,
                                   wrong, sizeof(wrong), EVO_V2_OP_REPLACE_EXPECTED)
                    != EVO_PROGRAM_UNAVAILABLE || read_one(api) != 42)
                failure = 2;
            else if (evo_write_typed_v2(api, "EVNEW", EVO_RAM_VAR_PYTHON,
                                        pair, sizeof(pair), EVO_V2_OP_REPLACE_EXPECTED)
                         != EVO_PROGRAM_BAD_ARGUMENT || read_one(api) != 42)
                failure = 3;
            else if (evo_write_typed_v2(api, "EVNEW", EVO_RAM_VAR_LIST,
                                        pair, 3u, EVO_V2_OP_REPLACE_EXPECTED)
                         != EVO_PROGRAM_BAD_ARGUMENT || read_one(api) != 42)
                failure = 4;
            else if (evo_write_typed_v2(api, "EVNEW", EVO_RAM_VAR_LIST,
                                        shape, sizeof(shape), EVO_V2_OP_REPLACE_EXPECTED)
                         != EVO_PROGRAM_BAD_ARGUMENT || read_one(api) != 42)
                failure = 5;
            else if (evo_write_typed_v2(api, "EVMOD", EVO_RAM_VAR_LIST,
                                        pair, sizeof(pair), EVO_V2_OP_REPLACE_EXPECTED)
                         != EVO_PROGRAM_UNAVAILABLE || read_one(api) != 42)
                failure = 6;
            else if (evo_write_typed_v2(api, "evnew", EVO_RAM_VAR_LIST,
                                        pair, sizeof(pair), EVO_V2_OP_REPLACE_EXPECTED)
                         != EVO_PROGRAM_BAD_ARGUMENT || read_one(api) != 42)
                failure = 7;
            else if (evo_write_typed_v2(api, "EVNEW", EVO_RAM_VAR_LIST,
                                        pair, sizeof(pair), 99u)
                         != EVO_PROGRAM_BAD_ARGUMENT || read_one(api) != 42)
                failure = 8;
            else {
                evo_program_api_v2 gated = *v2;
                gated.write_typed = route_probe;
                gated.capabilities = EVO_V2_CAP_APPVAR_BYTE200;
                if (evo_write_typed_v2(&gated.v1, "EzDcSave",
                                       EVO_RAM_VAR_APPVAR, pair, 2u,
                                       EVO_V2_OP_APPVAR_BYTE200) != 77)
                    failure = 11;
                else if (evo_write_appvar_byte200(&gated.v1, "EzDcSave",
                                                   (const uint8_t *)pair) != 77)
                    failure = 12;
                else if (evo_write_typed_v2(&gated.v1, "EVNEW",
                                            EVO_RAM_VAR_LIST, pair,
                                            sizeof(pair), EVO_V2_OP_REPLACE_EXPECTED)
                         != EVO_PROGRAM_UNAVAILABLE)
                    failure = 13;
                gated.capabilities = EVO_V2_CAP_LIST_REPLACE1;
                if (!failure && evo_write_typed_v2(&gated.v1, "EzDcSave",
                                                   EVO_RAM_VAR_APPVAR, pair, 2u,
                                                   EVO_V2_OP_APPVAR_BYTE200)
                        != EVO_PROGRAM_UNAVAILABLE)
                    failure = 14;
                if (!failure && read_one(api) != 42) failure = 15;
            }
        }
        if (failure == 0 && value == 42 && evo_key_token(event) == 0xe0c8u) {
            uint16_t pair[2] = {42u, 99u};
            if (evo_write_typed_v2(api, "EVNEW", EVO_RAM_VAR_LIST,
                                   pair, sizeof(pair), EVO_V2_OP_REPLACE_EXPECTED)
                    != 1 || read_one(api) != 99)
                failure = 9;
            else if (evo_write_typed_v2(api, "EVNEW", EVO_RAM_VAR_LIST,
                                        pair, sizeof(pair), EVO_V2_OP_REPLACE_EXPECTED)
                         != 0 || read_one(api) != 99)
                failure = 10;
            else value = 99;
        }
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      failure ? (uint16_t)(0xf800u | (failure << 5)) :
                      value == 99 ? 0x07e0u :
                      value == 42 ? 0x001fu : 0xffe0u);
    }
    if (evo_key_token(event) == 0xe0c8u) return EVO_PROGRAM_EXIT;
    if (evo_key_token(event) == 0xe004u && value == EVO_PROGRAM_UNAVAILABLE) {
        if (evo_ram_create_small_int_list("EVNEW", initial, 1u) == 1)
            return EVO_PROGRAM_EXIT;
    }
    return EVO_PROGRAM_CONTINUE;
}
'''


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def symbol(obj: Path, name: str) -> int:
    symbols = subprocess.check_output(
        ["arm-none-eabi-nm", "--defined-only", str(obj)], text=True)
    match = re.search(rf"^([0-9a-f]+)\s+[Tt]\s+{name}$",
                      symbols, re.MULTILINE)
    if not match:
        raise RuntimeError(f"runner symbol {name} was not emitted")
    return int(match.group(1), 16)


def build_runner(output: Path, *, write_helper: str = WRITE_HELPER,
                 capabilities: str = "EVO_V2_CAP_LIST_REPLACE1") -> tuple[bytes, dict]:
    original = (ROOT / "payload/evo_program_runner.c").read_text(encoding="ascii")
    markers = ("#include \"evo_program.h\"", "        api->size = sizeof(*api);",
               "        api->read_var = 0;", "        api->write_var = 0;",
               "#define RUNNER_STATE ((volatile uint32_t *)0x20161000u)",
               "#define RUNNER_API ((evo_program_api_v1 *)0x20161100u)")
    if any(original.count(marker) != 1 for marker in markers):
        raise RuntimeError("v1 runner injection points changed")

    def compile_with(read_pointer: int, write_pointer: int, label: str):
        source = original.replace(markers[0],
                                  '#include "evo_program_v2.h"\n#include "evo_ram_list.h"')
        source = source.replace(markers[4],
                                f"#define RUNNER_STATE ((volatile uint32_t *)0x{V2_STATE_RAM:08x}u)")
        source = source.replace(markers[5],
                                f"#define RUNNER_API ((evo_program_api_v1 *)0x{V2_API_RAM:08x}u)")
        source = source.replace(markers[1],
                                "        api->size = sizeof(evo_program_api_v2);")
        source = source.replace(markers[2],
                                "        api->read_var = (int32_t (*)(const char *, void *, uint32_t))"
                                f"(uintptr_t)0x{read_pointer:08x}u;")
        source = source.replace(markers[3],
                                "        api->write_var = 0;\n"
                                "        evo_program_api_v2 *v2 = (evo_program_api_v2 *)api;\n"
                                "        v2->version = EVO_PROGRAM_ABI_V2;\n"
                                f"        v2->capabilities = {capabilities};\n"
                                "        v2->write_typed = (int32_t (*)(const char *, uint32_t,"
                                " const void *, uint32_t, uint32_t))"
                                f"(uintptr_t)0x{write_pointer:08x}u;")
        path = output / f"runner-{label}.c"
        path.write_text(source + v8.HELPER + write_helper, encoding="ascii")
        code, _ = compile_payload(path, output / label)
        obj = output / label / "payload.o"
        return code, symbol(obj, "runner_read_ram_typed"), symbol(obj, "runner_write_list1")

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
        raise RuntimeError("v2 runner function addresses did not converge")
    if (len(code) % 4 or v8.RUNNER_RAM + len(code) > 0x20163000 or
            len(code) + v8.RUNNER_OFFSET + v8.APP_INFO_BYTES > RECORD_BYTES):
        raise RuntimeError("v2 runner exceeds 12 KiB resident record")
    return code, {"read_pointer": f"0x{read_pointer:08x}",
                  "write_pointer": f"0x{write_pointer:08x}",
                  "runner_bytes": len(code), "runner_sha256": digest(code)}


def step(output: Path, label: str, cli: Path, bundle: Path, flash: Path,
         prior: Path, keys: str, expected: tuple[int, int, int] | None = None,
         cycles: int = 1200000000, resets: int = 0,
         screen_sha: str | None = None) -> Path:
    state, screen = output / f"{label}.state", output / f"{label}.png"
    report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(prior),
                 "--keys", keys, "--max-cycles", str(cycles),
                 "--save-state", str(state), "--screenshot", str(screen))
    if f"resets: {resets} " not in report:
        raise RuntimeError(f"{label}: unexpected guest reset")
    if expected is not None and Image.open(screen).convert("RGB").getpixel((100, 100)) != expected:
        raise RuntimeError(f"{label}: screen color differs")
    if screen_sha is not None and digest(screen.read_bytes()) != screen_sha:
        raise RuntimeError(f"{label}: screen fingerprint differs")
    return state


def export_list(output: Path, label: str, cli: Path, bundle: Path,
                flash: Path, state: Path) -> bytes:
    client = load_client()
    directory = output / f"{label}-directory.cbor"
    run(output / f"{label}-directory.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(state),
        "--usb-get", "hh01/inf/res?name=directory&gotohome=1",
        "--usb-out", str(directory))
    rows = client.cbor_loads(directory.read_bytes())["data"]
    found = [row for row in rows if client.directory_display_name(row) == "EVNEW"]
    if len(found) != 1:
        raise RuntimeError(f"{label}: EVNEW is not unique in the directory")
    native = output / f"{label}.cbor"
    run(output / f"{label}-export.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(state),
        "--usb-get", "hh01/xfr/" + client.variable_resource_name(found[0]),
        "--usb-out", str(native))
    actual = client.cbor_loads(native.read_bytes())
    if actual["metaData"]["type"] != 1 or actual["metaData"]["flags"] != 0:
        raise RuntimeError(f"{label}: EVNEW is not a RAM list")
    return actual["data"]


def count_list(output: Path, label: str, cli: Path, bundle: Path,
               flash: Path, state: Path, expected: int) -> None:
    client = load_client()
    directory = output / f"{label}-directory.cbor"
    run(output / f"{label}-directory.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(state),
        "--usb-get", "hh01/inf/res?name=directory&gotohome=1",
        "--usb-out", str(directory))
    rows = client.cbor_loads(directory.read_bytes())["data"]
    found = sum(client.directory_display_name(row) == "EVNEW" for row in rows)
    if found != expected:
        raise RuntimeError(f"{label}: found {found} EVNEW lists, expected {expected}")


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-v2-write-list-", dir=ROOT / ".build"))
    runner, runner_meta = build_runner(output)
    previous_size = v8.RECORD_BYTES
    try:
        v8.RECORD_BYTES = RECORD_BYTES
        flash, layout = v8.build_flash(output, runner)
    finally:
        v8.RECORD_BYTES = previous_size
    signed = flash.read_bytes()[16 + 0x380000:16 + 0x680000]
    boot(output, "initial-home", cli, bundle, flash)
    source = output / "v2-probe.c"
    source.write_text(PROGRAM, encoding="ascii")
    carrier = output / "V2PROB.py"
    build_program(source, output / "V2PROB.evop", carrier, linked=True)
    run(output / "send-probe.txt", str(sender), str(bundle), str(flash),
        str(carrier), "V2PROB", str(output / "sent.state"), "--archive")
    archived = output / "EVMOD.py"
    archived.write_text("print('ARCHIVED')\n", encoding="ascii")
    run(output / "send-archive.txt", str(sender), str(bundle), str(flash),
        str(archived), "EVMOD", str(output / "archive.state"), "--archive")
    home = boot(output, "home", cli, bundle, flash)
    opened = step(output, "before-create", cli, bundle, flash, home,
                  "down down down down enter wait=300", (255, 255, 0))
    created = step(output, "create", cli, bundle, flash, opened,
                   "up wait=300")
    if digest((output / "create.png").read_bytes()) != HOME_SHA256:
        raise RuntimeError("list create did not return Home")
    created_export = export_list(output, "created", cli, bundle, flash, created)
    if created_export != bytes.fromhex("e5002a0001001f00d90000"):
        raise RuntimeError("native list export is not the created value 42")
    opened = step(output, "before-update", cli, bundle, flash, created,
                  "down down down down enter wait=300", (0, 0, 255))
    refused = step(output, "refusal", cli, bundle, flash, opened,
                   "down wait=300", (0, 0, 255))
    refused_export = export_list(output, "refused", cli, bundle, flash, refused)
    if refused_export != created_export:
        raise RuntimeError("refused v2 writes changed the native RAM list")
    updated = step(output, "update-and-exit", cli, bundle, flash, refused,
                   "yequ wait=300", screen_sha=HOME_SHA256)
    updated_export = export_list(output, "updated", cli, bundle, flash, updated)
    if updated_export != bytes.fromhex("e500630001001f00d90000"):
        raise RuntimeError("native list export is not the updated value 99")
    home = updated
    archived_payloads = active_payloads(flash.read_bytes())
    menu = step(output, "gc-menu", cli, bundle, flash, home,
                "2nd 0 " + "down " * 94 + "enter enter wait=300",
                cycles=2400000000)
    if screen_pixels(output / "gc-menu.png") != GC_MENU_PIXELS:
        raise RuntimeError("GarbageCollect confirmation differs")
    done = step(output, "gc-done", cli, bundle, flash, menu,
                "down enter wait=1000")
    if gc_done_pixels(output / "gc-done.png") != GC_DONE_CONTENT:
        raise RuntimeError("GarbageCollect Done differs")
    home = step(output, "gc-home", cli, bundle, flash, done,
                "on wait=300", screen_sha=HOME_SHA256)
    if export_list(output, "after-gc", cli, bundle, flash, home) != updated_export:
        raise RuntimeError("GarbageCollect changed the RAM list")
    updated = step(output, "after-gc-open", cli, bundle, flash, home,
                   "down down down down enter wait=300", (0, 255, 0))
    home = step(output, "after-gc-exit", cli, bundle, flash, updated,
                "yequ wait=300", screen_sha=HOME_SHA256)
    reset_stages = (
        ("reset-memory", "2nd toggle wait=500", 0, SCREENS["memory"]),
        ("reset-menu", "7 wait=500", 0, SCREENS["reset_menu"]),
        ("reset-confirm", "1 wait=500", 0, SCREENS["confirm"]),
        ("reset-cleared", "2 wait=1000", 1, SCREENS["cleared"]),
        ("reset-home", "enter wait=300", 1, HOME_SHA256),
    )
    for label, keys, resets, expected_screen in reset_stages:
        home = step(output, label, cli, bundle, flash, home, keys,
                    resets=resets, screen_sha=expected_screen)
    count_list(output, "after-reset", cli, bundle, flash, home, 0)
    opened = step(output, "after-reset-open", cli, bundle, flash, home,
                  "down down down down enter wait=300", (255, 255, 0),
                  resets=1)
    home = step(output, "after-reset-exit", cli, bundle, flash, opened,
                "yequ wait=300", resets=1, screen_sha=HOME_SHA256)
    if active_payloads(flash.read_bytes()) != archived_payloads:
        raise RuntimeError("GC or Reset RAM changed active Archive payloads")
    if flash.read_bytes()[16 + 0x380000:16 + 0x680000] != signed:
        raise RuntimeError("v2 RAM write changed signed images")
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
    summary = {**layout, **runner_meta,
               "runner_state_ram": f"0x{V2_STATE_RAM:08x}",
               "runner_api_ram": f"0x{V2_API_RAM:08x}",
               "versioned_v2_table": True,
               "create_then_replace1": True,
               "negative_controls_and_native_export_rollback": True,
               "native_export_changed_once_then_survived_gc": True,
               "reset_ram_removed_list_and_app_reopened": True,
               "active_archive_payloads_unchanged": True,
               "signed_images_unchanged": True,
               "existing_v1_color_toggle_open_and_exit": True,
               "scope": "host-laid 12 KiB record, disposable emulator only",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
