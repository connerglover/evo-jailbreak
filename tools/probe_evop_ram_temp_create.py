"""Emulator-only trial of OS-managed temporary list allocation from EVOP."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from PIL import Image

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_evo_program import build
from package_resident_bundle_transfer import load_client
from probe_saved_registers import read_saved
from validate_archive_wrap import run


SOURCE_FLASH = ROOT / ".build/dynamic-gc-one-reset-2yw0a9nk/working.flash"
SOURCE_SHA256 = "dd431b92fa06dc04079562c127247494c19f843aeb3720279aa295ec18e5cbc5"
RUNNER_SHA256 = "d85c0aa263ac51e35ffa1ddd29db67601c21fd77e661886decbf9cdac38369c7"
EXPECTED_FILE = ROOT / ".build/ram-list-layout-3_9odx09/EVLST.8xl2"
EXPECTED_SHA256 = "5cadacc3ec2428f8fc132a0d155ed0f4ce818dba5bebadd2aece244d632fd435"
WRONG_SIZE_FILE = ROOT / ".build/ram-list-layout-fj81t5kt/EVSAV.8xl2"
WRONG_SIZE_SHA256 = "034b9951189cf0f70865796bcecb5630c7727b4bc3618e0d50cbac0fe95c1c51"
OUTPUT_PREFIX = "evop-temp-create-"
LAUNCH_KEYS = "on wait=300 down down down down enter wait=300"
SCOPE = "disposable v5 emulator; raw temporary OS list allocation"
NEGATIVE_RGB = (255, 0, 0)
OTHER_NAME: str | None = None
OTHER_EXPECTED_FILE: Path | None = None
OTHER_EXPECTED_SHA256: str | None = None
MORE_EXPECTED: dict[str, tuple[Path, str]] = {}
PROBE = r'''
#include "evo_program.h"

static const uint16_t target[] = {
    0x8200u, 0xe836u, 0xe804u, 0xe815u, 0xe812u, 0xe800u, 0xe815u, 0u
};
static int matches(unsigned a, unsigned b, unsigned c) {
    uint16_t found[11], elements = 0;
    if (evo_ram_list_tokens("EVSAV", found, 11u, &elements) != 11 ||
            elements != 3u) return 0;
    const uint16_t tokens[11] = {
        0xe5u, (uint16_t)c, 1u, 31u, (uint16_t)b, 1u,
        31u, (uint16_t)a, 1u, 31u, 0xd9u
    };
    for (unsigned at = 0; at < 11u; ++at)
        if (found[at] != tokens[at]) return 0;
    return 1;
}

static int python_name_collision(void) {
    uint32_t manager_at = *(volatile uint32_t *)0x00392aa0u;
    if (manager_at < 0x20000000u || manager_at > 0x2017ffc0u ||
            (manager_at & 3u)) return 1;
    const volatile uint32_t *manager =
        (const volatile uint32_t *)(uintptr_t)manager_at;
    uint32_t start = manager[12], end = manager[11];
    if (start < 0x20100004u || end > 0x20180000u || start >= end ||
            end - start > 4096u || ((start | end) & 3u)) return 1;
    const uint16_t wanted[5] = {0xe804u, 0xe815u, 0xe812u, 0xe800u, 0xe815u};
    for (uint32_t slot = start + 4u; slot < end; slot += 4u) {
        uint32_t at = *(volatile uint32_t *)(uintptr_t)slot;
        if (at < 0x20100000u || at > 0x2017ffd0u || (at & 3u)) continue;
        const volatile uint32_t *meta =
            (const volatile uint32_t *)(uintptr_t)at;
        if (meta[0] != 0x1111u || meta[1] != 0u ||
                (meta[2] != 0x501u && meta[2] != 0x701u) ||
                meta[4] != slot - 4u) continue;
        const volatile uint16_t *name =
            (const volatile uint16_t *)(uintptr_t)(at + 24u);
        unsigned equal = name[5] == 0u;
        for (unsigned index = 0; index < 5u; ++index)
            equal &= name[index] == wanted[index];
        if (equal) return 1;
    }
    return 0;
}

static int create(unsigned a, unsigned b, unsigned c) {
    if (a > 99u || b > 99u || c > 99u) return -1;
    if (matches(a, b, c)) return 2;
    if (evo_ram_list_tokens("EVSAV", 0, 0, 0) != EVO_PROGRAM_UNAVAILABLE ||
            python_name_collision() ||
            *(volatile uint32_t *)0x00382504u != 0xf0002500u ||
            *(volatile uint32_t *)0x00384a5cu != 0xb08db5f0u)
        return 0;
    uint32_t manager_at = *(volatile uint32_t *)0x00392aa0u;
    if (manager_at < 0x20000000u || manager_at > 0x2017ffc0u ||
            (manager_at & 3u)) return 0;
    uint32_t (*allocate)(uint32_t, uint32_t) =
        (uint32_t (*)(uint32_t, uint32_t))0x00451021u;
    uint32_t slot = allocate(1u, 35u);
    const volatile uint32_t *manager =
        (const volatile uint32_t *)(uintptr_t)manager_at;
    if (slot < 0x20100004u || slot > 0x2017ffc0u || (slot & 3u) ||
            slot < manager[12] || slot >= manager[11]) return 0;
    uint32_t body = *(volatile uint32_t *)(uintptr_t)slot;
    if (body < 0x20100000u || body > 0x2017ffe0u || (body & 3u) ||
            body + 35u > 0x20180000u) return 0;
    volatile uint8_t *bytes = (volatile uint8_t *)(uintptr_t)body;
    for (unsigned at = 0; at < 35u; ++at) bytes[at] = 0u;
    *(volatile uint32_t *)(uintptr_t)body = 0x00030102u;
    *(volatile uint32_t *)(uintptr_t)(body + 4u) = 11u;
    volatile uint16_t *out = (volatile uint16_t *)(uintptr_t)(body + 8u);
    const uint16_t tokens[11] = {
        0xe5u, (uint16_t)c, 1u, 31u, (uint16_t)b, 1u,
        31u, (uint16_t)a, 1u, 31u, 0xd9u
    };
    for (unsigned at = 0; at < 11u; ++at) out[at] = tokens[at];
    int32_t (*assign)(const uint16_t *, uint32_t, uint32_t) =
        (int32_t (*)(const uint16_t *, uint32_t, uint32_t))0x0044c089u;
    (void)assign(target + 1, slot, 0u);
    return matches(a, b, c) ? 1 : 0;
}

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0]) {
        if (create(100u, 55u, 66u) != -1) return EVO_PROGRAM_BAD_ARGUMENT;
        int result = create(44u, 55u, 66u);
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      result == 1 ? 0x07e0u :
                      result == 2 ? 0x001fu : 0xf800u);
    }
    if (evo_key_token(event) == 0xe0c8u) return EVO_PROGRAM_EXIT;
    return EVO_PROGRAM_CONTINUE;
}
'''


def main() -> None:
    fixture = SOURCE_FLASH.read_bytes()
    if hashlib.sha256(fixture).hexdigest() != SOURCE_SHA256 or \
            hashlib.sha256(EXPECTED_FILE.read_bytes()).hexdigest() != EXPECTED_SHA256 or \
            hashlib.sha256(WRONG_SIZE_FILE.read_bytes()).hexdigest() != WRONG_SIZE_SHA256:
        raise RuntimeError("fixture changed")
    if OTHER_EXPECTED_FILE is not None and (
            OTHER_EXPECTED_SHA256 is None or
            hashlib.sha256(OTHER_EXPECTED_FILE.read_bytes()).hexdigest() !=
            OTHER_EXPECTED_SHA256):
        raise RuntimeError("secondary list fixture changed")
    for path, digest in MORE_EXPECTED.values():
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"additional list fixture changed: {path}")
    records = [item for item in entries(fixture)
               if item.name == "GCFIXC" and item.status == 255]
    if len(records) != 1 or hashlib.sha256(
            fixture[16 + records[0].data + 3072:
                    16 + records[0].data + 3072 + 736]).hexdigest() != RUNNER_SHA256:
        raise RuntimeError("v5 relocated runner changed")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix=OUTPUT_PREFIX, dir=ROOT / ".build"))
    flash = output / "working.flash"
    flash.write_bytes(fixture)
    source = output / "probe.c"
    source.write_text(PROBE, encoding="ascii")
    carrier = output / "LTEMP.py"
    build(source, output / "LTEMP.evop", carrier, linked=True)
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(carrier), "LTEMP", str(output / "sent.state"), "--archive")
    before = flash.read_bytes()[16 + 0x380000:16 + 0x1000000]
    collision_flash = output / "collision.flash"
    collision_flash.write_bytes(flash.read_bytes())
    collision = output / "EVSAV.py"
    collision.write_text("print('COLLISION')\n", encoding="ascii")
    run(output / "send-collision.txt", str(sender), str(bundle), str(collision_flash),
        str(collision), "EVSAV", str(output / "collision.state"))
    rejected_screen = output / "collision.png"
    rejected = run(output / "collision.txt", str(cli), "run", str(bundle),
                   "--flash-file", str(collision_flash), "--load-state",
                   str(output / "collision.state"), "--keys",
                   LAUNCH_KEYS,
                   "--break", "0x0044c088", "--max-cycles", "1200000000",
                   "--screenshot", str(rejected_screen))
    if ("stop: breakpoint" in rejected or "resets: 0 " not in rejected or
            Image.open(rejected_screen).convert("RGB").getpixel((100, 100)) !=
            NEGATIVE_RGB or collision_flash.read_bytes()[
                16 + 0x380000:16 + 0x1000000] != before):
        raise RuntimeError("Python target collision was not refused")
    wrong_size_flash = output / "wrong-size.flash"
    wrong_size_flash.write_bytes(flash.read_bytes())
    run(output / "send-wrong-size.txt", str(sender), str(bundle),
        str(wrong_size_flash), str(WRONG_SIZE_FILE), "EVSAV",
        str(output / "wrong-size.state"), "--ram-list-file")
    wrong_size_screen = output / "wrong-size.png"
    wrong_size = run(output / "wrong-size.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(wrong_size_flash), "--load-state",
                     str(output / "wrong-size.state"), "--keys",
                     LAUNCH_KEYS,
                     "--break", "0x0044c088", "--max-cycles", "1200000000",
                     "--screenshot", str(wrong_size_screen))
    if ("stop: breakpoint" in wrong_size or "resets: 0 " not in wrong_size or
            Image.open(wrong_size_screen).convert("RGB").getpixel((100, 100)) !=
            NEGATIVE_RGB or wrong_size_flash.read_bytes()[
                16 + 0x380000:16 + 0x1000000] != before):
        raise RuntimeError("wrong-size target list was not refused")
    classified = output / "classified.state"
    report = run(output / "classify.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(output / "sent.state"),
                 "--keys", LAUNCH_KEYS,
                 "--break", "0x0038ce58", "--max-cycles", "1200000000",
                 "--save-state", str(classified))
    result = {"classification_break_reached":
                  "stop: breakpoint pc=0x0038ce58" in report,
              "python_target_collision_refused": True,
              "wrong_size_target_refused": True,
              "scope": SCOPE,
              "evidence_dir": str(output)}
    if result["classification_break_reached"]:
        result["classifier"] = read_saved(cli, bundle, flash, classified)["registers"]["r9"]
        state = classified
    else:
        state = output / "sent.state"
    screen = output / "result.png"
    completed = output / "completed.state"
    follow = run(output / "follow.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(state),
                 *([] if result["classification_break_reached"] else
                   ["--keys", LAUNCH_KEYS]),
                 "--max-cycles", "400000000", "--save-state", str(completed),
                 "--screenshot", str(screen), "--uart")
    result["guest_reset"] = "resets: 0 " not in follow
    result["screen_rgb"] = Image.open(screen).convert("RGB").getpixel((100, 100))
    result["persistent_unchanged"] = flash.read_bytes()[
        16 + 0x380000:16 + 0x1000000] == before
    if not result["guest_reset"]:
        exited = output / "after-key.state"
        exit_report = run(output / "exit.txt", str(cli), "run", str(bundle),
                          "--flash-file", str(flash), "--load-state", str(completed),
                          "--keys", "yequ wait=300", "--max-cycles", "400000000",
                          "--save-state", str(exited))
        result["key_stimulus_without_reset"] = "resets: 0 " in exit_report
        directory = output / "directory.cbor"
        run(output / "directory.txt", str(cli), "run", str(bundle),
            "--flash-file", str(flash), "--load-state", str(exited),
            "--usb-get", "hh01/inf/res?name=directory&gotohome=1",
            "--usb-out", str(directory))
        client = load_client()
        rows = client.cbor_loads(directory.read_bytes())["data"]
        result["directory_evsav_count"] = sum(
            client.directory_display_name(row) == "EVSAV" for row in rows)
        if result["directory_evsav_count"] == 1:
            row = next(row for row in rows if client.directory_display_name(row) == "EVSAV")
            native = output / "EVSAV.cbor"
            run(output / "export.txt", str(cli), "run", str(bundle),
                "--flash-file", str(flash), "--load-state", str(exited),
                "--usb-get", "hh01/xfr/" + client.variable_resource_name(row),
                "--usb-out", str(native))
            result["export_matches_stock_values"] = (
                client.cbor_loads(native.read_bytes())["data"] ==
                client.cbor_loads(EXPECTED_FILE.read_bytes()[:-2])["data"])
        if OTHER_NAME is not None:
            other_rows = [row for row in rows if
                          client.directory_display_name(row) == OTHER_NAME]
            result["other_directory_count"] = len(other_rows)
            if len(other_rows) == 1 and OTHER_EXPECTED_FILE is not None:
                other_native = output / f"{OTHER_NAME}.cbor"
                run(output / "other-export.txt", str(cli), "run", str(bundle),
                    "--flash-file", str(flash), "--load-state", str(exited),
                    "--usb-get", "hh01/xfr/" +
                    client.variable_resource_name(other_rows[0]),
                    "--usb-out", str(other_native))
                result["other_export_matches_stock"] = (
                    client.cbor_loads(other_native.read_bytes())["data"] ==
                    client.cbor_loads(OTHER_EXPECTED_FILE.read_bytes()[:-2])["data"])
        for variable_name, (expected_file, _) in MORE_EXPECTED.items():
            extra_rows = [row for row in rows if
                          client.directory_display_name(row) == variable_name]
            result[f"{variable_name}_directory_count"] = len(extra_rows)
            if len(extra_rows) == 1:
                extra_native = output / f"{variable_name}.cbor"
                run(output / f"{variable_name}-export.txt", str(cli), "run",
                    str(bundle), "--flash-file", str(flash), "--load-state",
                    str(exited), "--usb-get", "hh01/xfr/" +
                    client.variable_resource_name(extra_rows[0]),
                    "--usb-out", str(extra_native))
                result[f"{variable_name}_export_matches_stock"] = (
                    client.cbor_loads(extra_native.read_bytes())["data"] ==
                    client.cbor_loads(expected_file.read_bytes()[:-2])["data"])
        again = output / "again.png"
        again_report = run(output / "again.txt", str(cli), "run", str(bundle),
                           "--flash-file", str(flash), "--load-state", str(exited),
                           "--keys", "enter wait=300", "--break", "0x0044c088",
                           "--max-cycles", "400000000", "--save-state",
                           str(output / "again.state"), "--screenshot", str(again))
        result["later_key_did_not_assign"] = (
            "stop: breakpoint" not in again_report and "resets: 0 " in again_report)
        result["repeat_screen_rgb"] = Image.open(again).convert("RGB").getpixel((100, 100))
        repeated_directory = output / "repeat-directory.cbor"
        run(output / "repeat-directory.txt", str(cli), "run", str(bundle),
            "--flash-file", str(flash), "--load-state", str(output / "again.state"),
            "--usb-get", "hh01/inf/res?name=directory&gotohome=1",
            "--usb-out", str(repeated_directory))
        result["repeat_directory_evsav_count"] = sum(
            client.directory_display_name(row) == "EVSAV" for row in
            client.cbor_loads(repeated_directory.read_bytes())["data"])
        if OTHER_NAME is not None:
            result["repeat_other_directory_count"] = sum(
                client.directory_display_name(row) == OTHER_NAME for row in
                client.cbor_loads(repeated_directory.read_bytes())["data"])
        for variable_name in MORE_EXPECTED:
            result[f"{variable_name}_repeat_directory_count"] = sum(
                client.directory_display_name(row) == variable_name for row in
                client.cbor_loads(repeated_directory.read_bytes())["data"])
    result["general_write_var_available"] = False
    result["app_exit_or_relaunch_proven"] = False
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    if (result["guest_reset"] or not result["persistent_unchanged"] or
            not result.get("key_stimulus_without_reset") or
            result.get("directory_evsav_count") != 1 or
            not result.get("export_matches_stock_values") or
            not result.get("later_key_did_not_assign") or
            result.get("repeat_directory_evsav_count") != 1 or
            (OTHER_NAME is not None and (
                result.get("other_directory_count") != 1 or
                not result.get("other_export_matches_stock") or
                result.get("repeat_other_directory_count") != 1)) or
            any(result.get(f"{variable_name}_directory_count") != 1 or
                not result.get(f"{variable_name}_export_matches_stock") or
                result.get(f"{variable_name}_repeat_directory_count") != 1
                for variable_name in MORE_EXPECTED) or
            tuple(result.get("repeat_screen_rgb", ())) != (0, 0, 255)):
        raise RuntimeError("raw temporary object did not pass lifecycle controls")


if __name__ == "__main__":
    main()
