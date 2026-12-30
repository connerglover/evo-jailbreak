"""Validate bounded variable-length RAM list replacement on disposable v5."""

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
from probe_evop_archive_record import GC_MENU_PIXELS, screen_pixels
import probe_evop_ram_temp_create as base
from validate_archive_wrap import HOME_SHA256, run
from validate_ram_reset_menu import SCREENS


OLD = ROOT / ".build/ram-list-layout-xxpus_1a/EVLST.8xl2"
OLD_SHA = "41498e303036d36f657c82b15f9a924d791d7da9b212636f93f93746702ccf8d"
NEW = ROOT / ".build/ram-list-layout-hwcz2a8f/EVLST.8xl2"
NEW_SHA = "54f9de7c166b17393227a255a9e16b67b1aa71d655f1edd5f63fb88a5ccd4c48"
SOURCE = r'''
#include "evo_ram_list.h"
static const uint16_t old_values[4] = {0u, 99u, 100u, 255u};
static const uint16_t new_values[4] = {0u, 50u, 500u, 999u};
static const uint16_t wrong_values[4] = {0u, 99u, 100u, 254u};
static const uint16_t shape_change[4] = {1u, 50u, 500u, 999u};
static int ran;
int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1)) return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0] && !ran) {
        ran = 1;
        uint16_t current[26], elements = 0;
        if (evo_ram_list_tokens("EVLST", current, 26u, &elements) == 13 &&
                elements == 4u && current[1] == 999u &&
                current[4] == 500u && current[7] == 50u &&
                current[10] == 0u) {
            evo_fill_rect(api, 0, 0, api->width, api->height, 0x001fu);
            return EVO_PROGRAM_CONTINUE;
        }
        int32_t result = evo_ram_list_replace_small_ints("EVLST", wrong_values,
                                                          new_values, 4u);
        if (result != EVO_PROGRAM_UNAVAILABLE) result = -9;
        else if (evo_ram_list_replace_small_ints("EVLST", old_values,
                 shape_change, 4u) != EVO_PROGRAM_BAD_ARGUMENT) result = -10;
        else if (evo_ram_list_replace_small_ints("EVLST", old_values,
                 new_values, 0u) != EVO_PROGRAM_BAD_ARGUMENT) result = -11;
        else if (evo_ram_list_replace_small_ints("EVLST", old_values,
                 new_values, 9u) != EVO_PROGRAM_BAD_ARGUMENT) result = -12;
        else if (evo_ram_list_replace_small_ints("EVLS", old_values,
                 new_values, 4u) != EVO_PROGRAM_BAD_ARGUMENT) result = -13;
        else result = evo_ram_list_replace_small_ints("EVLST", old_values,
                                                       new_values, 4u);
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      result == 4 ? 0x07e0u : result == 0 ? 0x001fu :
                      0xf800u);
    }
    if (evo_key_token(event) == 0xe0c8u) return EVO_PROGRAM_EXIT;
    return EVO_PROGRAM_CONTINUE;
}
'''


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def active_payloads(image: bytes) -> list[tuple[str, str]]:
    return sorted((item.name, hashlib.sha256(
        image[16 + item.data:16 + item.header]).hexdigest())
        for item in entries(image) if item.status == 255)


def gc_done_pixels(path: Path) -> str:
    image = Image.open(path).convert("RGB")
    # The Done screen's left-edge cursor differs by guest timing. The OS
    # title and Done message are identical after masking it and the battery.
    image.paste((0, 0, 0), (294, 0, 304, 11))
    image.paste((0, 0, 0), (0, 75, 8, 95))
    return hashlib.sha256(image.tobytes()).hexdigest()


GC_DONE_CONTENT = "cc9d0d1afab8d7036a24265a71e4f2a7c76fc2feb7b9729c18c6ad2de7b2a661"


def main() -> None:
    fixture = base.SOURCE_FLASH.read_bytes()
    if (hashlib.sha256(fixture).hexdigest() != base.SOURCE_SHA256 or
            digest(OLD) != OLD_SHA or digest(NEW) != NEW_SHA):
        raise RuntimeError("pinned fixture changed")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-list-replace-general-", dir=ROOT / ".build"))
    negative_source = SOURCE.replace(
        'else result = evo_ram_list_replace_small_ints("EVLST", old_values,\n'
        '                                                       new_values, 4u);',
        'else result = 4;')
    if negative_source == SOURCE:
        raise RuntimeError("negative control source changed")
    negative_flash = output / "negative.flash"
    negative_flash.write_bytes(fixture)
    negative_c = output / "negative.c"
    negative_c.write_text(negative_source, encoding="ascii")
    negative_carrier = output / "LNEG.py"
    build(negative_c, output / "LNEG.evop", negative_carrier, linked=True)
    run(output / "send-negative.txt", str(sender), str(bundle), str(negative_flash),
        str(negative_carrier), "LNEG", str(output / "negative-program.state"),
        "--archive")
    run(output / "send-negative-list.txt", str(sender), str(bundle),
        str(negative_flash), str(OLD), "EVLST", str(output / "negative-ready.state"),
        "--ram-list-file")
    negative_screen = output / "negative.png"
    negative_report = run(output / "negative.txt", str(cli), "run", str(bundle),
                          "--flash-file", str(negative_flash), "--load-state",
                          str(output / "negative-ready.state"), "--keys",
                          base.LAUNCH_KEYS, "--max-cycles", "1200000000",
                          "--save-state", str(output / "negative.state"),
                          "--screenshot", str(negative_screen))
    if ("resets: 0 " not in negative_report or
            Image.open(negative_screen).convert("RGB").getpixel((100, 100)) !=
            (0, 255, 0)):
        raise RuntimeError("negative argument/mismatch controls failed")
    client = load_client()
    negative_directory = output / "negative-directory.cbor"
    run(output / "negative-directory.txt", str(cli), "run", str(bundle),
        "--flash-file", str(negative_flash), "--load-state",
        str(output / "negative.state"), "--usb-get",
        "hh01/inf/res?name=directory&gotohome=1", "--usb-out",
        str(negative_directory))
    negative_rows = client.cbor_loads(negative_directory.read_bytes())["data"]
    negative_matches = [row for row in negative_rows if
                        client.directory_display_name(row) == "EVLST"]
    if len(negative_matches) != 1:
        raise RuntimeError("negative control lost stock RAM list")
    negative_export = output / "negative-EVLST.cbor"
    run(output / "negative-export.txt", str(cli), "run", str(bundle),
        "--flash-file", str(negative_flash), "--load-state",
        str(output / "negative.state"), "--usb-get",
        "hh01/xfr/" + client.variable_resource_name(negative_matches[0]),
        "--usb-out", str(negative_export))
    if (client.cbor_loads(negative_export.read_bytes())["data"] !=
            client.cbor_loads(OLD.read_bytes()[:-2])["data"]):
        raise RuntimeError("negative controls changed source list")
    flash = output / "working.flash"
    flash.write_bytes(fixture)
    source = output / "replace.c"
    source.write_text(SOURCE, encoding="ascii")
    carrier = output / "LREPL.py"
    build(source, output / "LREPL.evop", carrier, linked=True)
    run(output / "send-program.txt", str(sender), str(bundle), str(flash),
        str(carrier), "LREPL", str(output / "program.state"), "--archive")
    run(output / "send-list.txt", str(sender), str(bundle), str(flash),
        str(OLD), "EVLST", str(output / "ready.state"), "--ram-list-file")
    protected = flash.read_bytes()[16 + 0x380000:16 + 0x1000000]
    signed = flash.read_bytes()[16 + 0x380000:16 + 0x680000]
    archived = active_payloads(flash.read_bytes())
    events = []

    def step(label: str, previous: Path, keys: str, color=None, home=False,
             resets: int = 0, screen_sha: str | None = None,
             max_cycles: int = 1200000000) -> Path:
        state, screen = output / f"{label}.state", output / f"{label}.png"
        report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(previous),
                     "--keys", keys, "--max-cycles", str(max_cycles),
                     "--save-state", str(state), "--screenshot", str(screen))
        pixel = Image.open(screen).convert("RGB").getpixel((100, 100))
        events.append({"stage": label, "pixel": pixel, "screen_sha256": digest(screen)})
        if (f"resets: {resets} " not in report or
                (color is not None and pixel != color) or
                (home and digest(screen) != HOME_SHA256) or
                (screen_sha is not None and digest(screen) != screen_sha)):
            raise RuntimeError(f"{label}: guest screen or reset changed")
        return state

    def export(label: str, state: Path) -> str:
        client = load_client()
        directory = output / f"{label}-directory.cbor"
        run(output / f"{label}-directory.txt", str(cli), "run", str(bundle),
            "--flash-file", str(flash), "--load-state", str(state),
            "--usb-get", "hh01/inf/res?name=directory&gotohome=1",
            "--usb-out", str(directory))
        rows = client.cbor_loads(directory.read_bytes())["data"]
        found = [row for row in rows if client.directory_display_name(row) == "EVLST"]
        if len(found) != 1:
            raise RuntimeError(f"{label}: RAM list not unique in OS directory")
        native = output / f"{label}.cbor"
        run(output / f"{label}-export.txt", str(cli), "run", str(bundle),
            "--flash-file", str(flash), "--load-state", str(state),
            "--usb-get", "hh01/xfr/" + client.variable_resource_name(found[0]),
            "--usb-out", str(native))
        actual = client.cbor_loads(native.read_bytes())
        stock = client.cbor_loads(NEW.read_bytes()[:-2])
        if (actual["data"] != stock["data"] or
                actual["metaData"]["type"] != 1 or
                actual["metaData"]["flags"] != 0):
            raise RuntimeError(f"{label}: native export differs from stock")
        return hashlib.sha256(actual["data"]).hexdigest()

    def count_list(label: str, state: Path, expected: int) -> None:
        directory = output / f"{label}-directory.cbor"
        run(output / f"{label}-directory.txt", str(cli), "run", str(bundle),
            "--flash-file", str(flash), "--load-state", str(state),
            "--usb-get", "hh01/inf/res?name=directory&gotohome=1",
            "--usb-out", str(directory))
        client = load_client()
        rows = client.cbor_loads(directory.read_bytes())["data"]
        count = sum(client.directory_display_name(row) == "EVLST" for row in rows)
        if count != expected:
            raise RuntimeError(f"{label}: expected {expected} RAM lists, found {count}")

    active = step("update", output / "ready.state", base.LAUNCH_KEYS)
    if tuple(events[-1]["pixel"]) not in ((0, 255, 0), (0, 0, 255)):
        raise RuntimeError("update callback refused or drew an error")
    first_export = export("updated", active)
    home = step("exit", active, "yequ wait=300", home=True)
    active = step("repeat", home, "down down down down enter wait=300",
                  color=(0, 0, 255))
    second_export = export("repeat", active)
    home = step("second-exit", active, "yequ wait=300", home=True)
    if first_export != second_export or flash.read_bytes()[
            16 + 0x380000:16 + 0x1000000] != protected:
        raise RuntimeError("repeat changed list or persistent flash")
    menu = step("gc-menu", home,
                "2nd 0 " + "down " * 94 + "enter enter wait=300",
                max_cycles=2400000000)
    if screen_pixels(output / "gc-menu.png") != GC_MENU_PIXELS:
        raise RuntimeError("GarbageCollect confirmation screen changed")
    done = step("gc-done", menu, "down enter wait=1000")
    if gc_done_pixels(output / "gc-done.png") != GC_DONE_CONTENT:
        raise RuntimeError("GarbageCollect Done screen changed")
    home = step("gc-home", done, "on wait=300", home=True)
    gc_export = export("after-gc", home)
    if (gc_export != first_export or
            flash.read_bytes()[16 + 0x380000:16 + 0x680000] != signed or
            active_payloads(flash.read_bytes()) != archived):
        raise RuntimeError("GarbageCollect changed list, signed images, or active Archive payloads")
    active = step("after-gc-launch", home, "down down down down enter wait=300",
                  color=(0, 0, 255))
    home = step("after-gc-exit", active, "yequ wait=300", home=True)
    reset_stages = (
        ("reset-memory", "2nd toggle wait=500", 0, SCREENS["memory"]),
        ("reset-menu", "7 wait=500", 0, SCREENS["reset_menu"]),
        ("reset-confirm", "1 wait=500", 0, SCREENS["confirm"]),
        ("reset-cleared", "2 wait=1000", 1, SCREENS["cleared"]),
        ("reset-home", "enter wait=300", 1, HOME_SHA256),
    )
    for label, keys, resets, expected_screen in reset_stages:
        home = step(label, home, keys, resets=resets,
                    screen_sha=expected_screen)
    count_list("after-reset", home, 0)
    active = step("after-reset-launch", home,
                  "down down down down enter wait=300", color=(255, 0, 0),
                  resets=1)
    home = step("after-reset-exit", active, "yequ wait=300", home=True,
                resets=1)
    if (flash.read_bytes()[16 + 0x380000:16 + 0x680000] != signed or
            active_payloads(flash.read_bytes()) != archived):
        raise RuntimeError("Reset RAM changed signed images or active Archive payloads")
    result = {"events": events, "native_data_sha256": first_export,
              "stock_file_sha256": NEW_SHA, "carrier_sha256": digest(carrier),
              "negative_controls_refused_without_list_change": True,
              "gc_preserved_updated_ram_list": True,
              "reset_ram_removed_list_and_app_remained_usable": True,
              "signed_images_and_active_archive_payloads_preserved": True,
              "scope": "disposable v5 emulator only; no hardware or COM4",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
