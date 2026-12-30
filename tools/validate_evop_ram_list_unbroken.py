"""Independently validate SDK RAM-list lifecycle without guest breakpoints."""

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
from probe_evop_archive_record import GC_DONE_PIXELS, GC_MENU_PIXELS, screen_pixels
import probe_evop_ram_temp_create as base
from validate_archive_wrap import HOME_SHA256, run
from validate_ram_reset_menu import SCREENS


STOCK_LIST = ROOT / ".build/ram-list-layout-bufsypms/EVLST.8xl2"
STOCK_SHA256 = "7ecb6147e18eb677fa072dedc6e31167ef5adb192fc84856157b925435818c0b"
CARRIER_SHA256 = "82e7914b37934fccb339b9a5e4da1228d28f2534e4e1d3fdc693a19884bab909"
SOURCE = r'''
#include "evo_program.h"
static const uint16_t values[2] = {7u, 8u};
int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1)) return EVO_PROGRAM_BAD_ARGUMENT;
    uint16_t key = evo_key_token(event);
    if (key == 0xe004u) {
        int32_t result = evo_ram_create_small_int_list("EVVAL", values, 2u);
        if (result == 2) return EVO_PROGRAM_EXIT;
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      result == 0 ? 0x07ffu : 0xf800u);
    } else if (key == 0xe0c8u) {
        return EVO_PROGRAM_EXIT;
    } else if (event && event[0]) {
        evo_fill_rect(api, 0, 0, api->width, api->height, 0x001fu);
    }
    return EVO_PROGRAM_CONTINUE;
}
'''


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def active_payloads(image: bytes) -> list[tuple[str, str]]:
    return sorted((item.name, hashlib.sha256(
        image[16 + item.data:16 + item.header]).hexdigest())
        for item in entries(image) if item.status == 255)


def main() -> None:
    fixture = base.SOURCE_FLASH.read_bytes()
    if hashlib.sha256(fixture).hexdigest() != base.SOURCE_SHA256 or \
            sha(STOCK_LIST) != STOCK_SHA256:
        raise RuntimeError("pinned v5 or stock list fixture changed")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-ram-unbroken-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    flash.write_bytes(fixture)
    c_file = output / "program.c"
    c_file.write_text(SOURCE, encoding="ascii")
    carrier = output / "EVRAM.py"
    build(c_file, output / "EVRAM.evop", carrier, linked=True)
    if sha(carrier) != CARRIER_SHA256:
        raise RuntimeError("SDK list carrier changed from pinned lifecycle fixture")
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(carrier), "EVRAM", str(output / "sent.state"), "--archive")
    signed = flash.read_bytes()[16 + 0x380000:16 + 0x680000]
    original_payloads = active_payloads(flash.read_bytes())
    client = load_client()
    stock = client.cbor_loads(STOCK_LIST.read_bytes()[:-2])
    events = []

    def step(label: str, previous: Path, keys: str, cycles: int,
             expected_resets: int, screen_sha: str | None = None,
             pixel: tuple[int, int, int] | None = None) -> Path:
        state = output / f"{label}.state"
        screen = output / f"{label}.png"
        report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(previous),
                     "--keys", keys, "--max-cycles", str(cycles),
                     "--save-state", str(state), "--screenshot", str(screen))
        digest = sha(screen)
        rgb = Image.open(screen).convert("RGB").getpixel((100, 100))
        events.append({"stage": label, "screen_sha256": digest, "pixel": rgb,
                       "resets": expected_resets})
        if (f"resets: {expected_resets} " not in report or
                (screen_sha is not None and digest != screen_sha) or
                (pixel is not None and rgb != pixel)):
            raise RuntimeError(f"{label}: screen or reset result changed")
        return state

    def check_list(label: str, state: Path, expected: int) -> None:
        directory = output / f"{label}-directory.cbor"
        report = run(output / f"{label}-directory.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(state),
                     "--usb-get", "hh01/inf/res?name=directory&gotohome=1",
                     "--usb-out", str(directory))
        if "usb: hh01/inf/res?name=directory&gotohome=1" not in report:
            raise RuntimeError(f"{label}: USB directory query failed")
        rows = client.cbor_loads(directory.read_bytes())["data"]
        found = [row for row in rows if client.directory_display_name(row) == "EVVAL"]
        if len(found) != expected:
            raise RuntimeError(f"{label}: expected {expected} EVVAL entries, found {len(found)}")
        entry = {"stage": label, "directory_evval_count": len(found)}
        if found:
            native = output / f"{label}-EVVAL.cbor"
            run(output / f"{label}-export.txt", str(cli), "run", str(bundle),
                "--flash-file", str(flash), "--load-state", str(state),
                "--usb-get", "hh01/xfr/" + client.variable_resource_name(found[0]),
                "--usb-out", str(native))
            decoded = client.cbor_loads(native.read_bytes())
            if (decoded["data"] != stock["data"] or
                    decoded["metaData"]["type"] != 1 or
                    decoded["metaData"]["flags"] != 0):
                raise RuntimeError(f"{label}: native list export differs from stock")
            entry["export_data_sha256"] = hashlib.sha256(decoded["data"]).hexdigest()
        events.append(entry)

    sent = output / "sent.state"
    check_list("before", sent, 0)
    home = step("first-create-home", sent,
                base.LAUNCH_KEYS + " up wait=300", 1200000000, 0,
                screen_sha=HOME_SHA256)
    check_list("created", home, 1)
    active = step("second-launch", home, "down down down down enter wait=300",
                  1200000000, 0, pixel=(0, 0, 255))
    active = step("second-up", active, "up wait=300", 400000000, 0,
                  pixel=(0, 255, 255))
    home = step("second-exit-home", active, "yequ wait=300", 400000000, 0,
                screen_sha=HOME_SHA256)
    check_list("second-exit", home, 1)

    menu = step("gc-menu", home,
                "2nd 0 " + "down " * 94 + "enter enter wait=300",
                2400000000, 0)
    if screen_pixels(output / "gc-menu.png") != GC_MENU_PIXELS:
        raise RuntimeError("GarbageCollect confirmation screen changed")
    done = step("gc-done", menu, "down enter wait=1000", 1000000000, 0)
    if screen_pixels(output / "gc-done.png") != GC_DONE_PIXELS:
        raise RuntimeError("GarbageCollect Done screen changed")
    home = step("gc-home", done, "on wait=300", 400000000, 0,
                screen_sha=HOME_SHA256)
    check_list("after-gc", home, 1)
    active = step("after-gc-launch", home, "down down down down enter wait=300",
                  1200000000, 0, pixel=(0, 0, 255))
    active = step("after-gc-up", active, "up wait=300", 400000000, 0,
                  pixel=(0, 255, 255))
    home = step("after-gc-exit", active, "yequ wait=300", 400000000, 0,
                screen_sha=HOME_SHA256)

    stages = (
        ("reset-memory", "2nd toggle wait=500", 850000000, 0, "memory"),
        ("reset-menu", "7 wait=500", 300000000, 0, "reset_menu"),
        ("reset-confirm", "1 wait=500", 300000000, 0, "confirm"),
        ("reset-cleared", "2 wait=1000", 600000000, 1, "cleared"),
        ("reset-home", "enter wait=300", 300000000, 1, "home"),
    )
    for label, keys, cycles, resets, picture in stages:
        home = step(label, home, keys, cycles, resets,
                    screen_sha=HOME_SHA256 if picture == "home" else SCREENS[picture])
    check_list("after-reset", home, 0)
    home = step("recreated-home", home, "down down down down enter wait=300 up wait=300",
                1200000000, 1, screen_sha=HOME_SHA256)
    check_list("recreated", home, 1)
    final = flash.read_bytes()
    if (final[16 + 0x380000:16 + 0x680000] != signed or
            active_payloads(final) != original_payloads):
        raise RuntimeError("GC or Reset RAM changed signed images or active Archive payloads")
    result = {"events": events, "carrier_sha256": sha(carrier),
              "stock_fixture_sha256": STOCK_SHA256,
              "signed_images_unchanged": True,
              "active_archive_payloads_preserved": True,
              "breakpoints_used": False,
              "scope": "disposable emulator only; no COM4 or hardware access",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
