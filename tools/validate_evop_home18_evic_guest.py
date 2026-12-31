"""Check two EVIC/1-derived Home icons through the guest App lifecycle.

The 10 KiB GCFIXC record is appended to disposable emulator flash. Its Home
assets are compiled from two separately archived EVIC/1 records. This does
not install or transfer a physical calculator hook.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile

from PIL import Image

from archive_checkpoint_scan import entries, python_source
from audit_launcher_registry import ROOT, audit
from build_checkpoint_append_probe import FIXTURE_MANIFEST
from build_evo_program import build as build_program
from build_evop_registry import build as build_registry
from build_gc_boot_record import build as build_boot_record
from evo_sdk import package_carrier
from evop_home_evic import convert
from home_icon import decode as decode_home_icon, rgb888
from probe_apps_menu_regression import KEYS as APPS_KEYS, FIXED_APPS_LIST_SHA256
from probe_evop_home18_dispatch_guest import send
from probe_launcher_capacity import read_ram
import run_resident_v7_usb as physical_v7
from validate_archive_wrap import run
from validate_evop_home18_persistent_guest import (assert_dispatch, assert_home,
                                                 guest_run)
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256
from validate_ram_reset_menu import SCREENS
from validate_resident_stage_gc import active_hashes


SOURCE = ROOT / ".build/v7-dual-icon-lifecycle-5gihufbv/after-gc.flash"
SOURCE_SHA = "a83a70716f9657200ecfef17f8fb3473c0fd2ec22713ee814ced6e8f1832e5ac"
DEFAULT_DATA_SHA = "bfc9624bc997d9a5e4c32fcc44a8c7ea72968eb91b069c3b40513fd5a0a913ba"
PINNED_GD23_SHA = "d42a0234dc9c32f1ace6d4e2d55b3c0f0c14ca08778d8dcfbe6f81ada786aae9"
SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def make_icon_pngs(output: Path) -> None:
    navy, cyan, blue, yellow = 0x182d, 0x07ff, 0x035a, 0xffe0
    green, dark_green = 0x07e0, 0x03e0
    for index in range(2):
        for state in ("selected", "idle"):
            pixels = []
            for y in range(12):
                for x in range(12):
                    if index == 0:
                        distance = abs(x - 5) + abs(y - 5)
                        color = (yellow if distance < 2 else
                                 (cyan if state == "selected" else blue)
                                 if distance < 5 else navy)
                    else:
                        color = ((green if state == "selected" else dark_green)
                                 if x in (5, 6) or y in (5, 6) else navy)
                    pixels.append(rgb888(color))
            image = Image.new("RGB", (12, 12))
            image.putdata(pixels)
            image.save(output / f"icon{index}-{state}.png")


def stage_record(source: bytes, data: bytes) -> bytes:
    old = [e for e in entries(source) if e.name == "GCFIXC" and e.status == 255]
    if len(old) != 1 or old[0].length != 6144 or sha(
            source[16 + old[0].data:16 + old[0].header]) != DEFAULT_DATA_SHA:
        raise RuntimeError("pinned active GCFIXC differs")
    old = old[0]
    header = bytearray(source[16 + old.header:16 + old.header + 44])
    struct.pack_into("<I", header, 16, len(data))
    next_header = old.data - 44
    next_data = next_header - len(data)
    if next_data < 0x680000 or source[16 + next_data:16 + next_header + 44] != \
            b"\xff" * (len(data) + 44):
        raise RuntimeError("guest replacement span is occupied")
    staged = bytearray(source)
    staged[16 + old.header + 4] = 0
    staged[16 + next_data:16 + next_header] = data
    staged[16 + next_header:16 + next_header + 44] = header
    found = [e for e in entries(staged) if e.name == "GCFIXC"]
    if (len(found) != 2 or sorted(e.status for e in found) != [0, 255] or
            staged[SIGNED] != source[SIGNED]):
        raise RuntimeError("guest GCFIXC append changed Archive chain or signed images")
    return bytes(staged)


def display_color(value: int) -> tuple[int, int, int]:
    return (((value >> 11) << 3) | ((value >> 13) & 7),
            (((value >> 5) & 63) << 2) | ((value >> 9) & 3),
            ((value & 31) << 3) | ((value >> 2) & 7))


def check_art(output: Path, prefix: str, cli: Path, bundle: Path,
              flash: Path, home: Path, resets: int,
              assets: tuple[tuple[bytes, bytes], tuple[bytes, bytes]]) -> dict[str, str]:
    screens = {}
    for focus, keys, label in ((16, "down down down down wait=300", "first"),
                               (17, "down down down down right wait=300", "second")):
        state, screen = guest_run(output, f"{prefix}-art-{label}", cli, bundle,
                                  flash, home, keys=keys, cycles=400000000,
                                  resets=resets)
        image = Image.open(screen).convert("RGB")
        for index, x0 in ((0, 23), (1, 93)):
            expected = assets[index][0 if focus == 16 + index else 1]
            palette, pixels = decode_home_icon(expected)
            for at, pixel in enumerate(pixels):
                if image.getpixel((x0 + at % 64, 167 + at // 64)) != \
                        display_color(palette[pixel]):
                    raise RuntimeError(f"{prefix}: EVIC Home art {index} differs at {at}")
        title_addr = 0x20140640 if focus == 16 else 0x20164000
        title = b"COLOR TOGGLE\0" if focus == 16 else b"GREEN PANEL\0"
        ram = read_ram(cli, bundle, flash, state,
                       {"pointer": (0x2013f2ac, 4), "title": (title_addr, 16)})
        if (int.from_bytes(ram["pointer"], "little") != title_addr or
                not ram["title"].startswith(title)):
            raise RuntimeError(f"{prefix}: Home title did not follow carrier")
        screens[label] = sha(screen.read_bytes())
        if focus == 17:
            _, idle_screen = guest_run(output, f"{prefix}-art-idle", cli,
                                       bundle, flash, state, keys="wait=3000",
                                       cycles=400000000, resets=resets)
            stable = Image.open(idle_screen).convert("RGB")
            for y in range(167, 231):
                for x in range(23, 157):
                    if image.getpixel((x, y)) != stable.getpixel((x, y)):
                        raise RuntimeError(f"{prefix}: icon flickered while idle")
            screens["idle"] = sha(idle_screen.read_bytes())
    if screens["first"] == screens["second"]:
        raise RuntimeError("two EVIC Home states are identical")
    return screens


def main() -> None:
    original = SOURCE.read_bytes()
    if sha(original) != SOURCE_SHA:
        raise RuntimeError("saved emulator source fixture changed")
    output = Path(tempfile.mkdtemp(prefix="evop-home18-evic-", dir=ROOT / ".build"))
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    for name, example in (("COLTOG", "color_toggle.c"),
                          ("NEWTEST", "green_panel.c")):
        build_program(ROOT / "sdk/examples" / example,
                      output / f"{name}.evop", output / f"{name}.py")
    make_icon_pngs(output)
    registry = {"programs": [
        {"name": "COLTOG", "title": "COLOR TOGGLE", "icon": "CTICON",
         "selected_rgb565": "0x07ff", "idle_rgb565": "0x035a",
         "selected_icon": "icon0-selected.png", "idle_icon": "icon0-idle.png",
         "evop": "COLTOG.evop"},
        {"name": "NEWTEST", "title": "GREEN PANEL", "icon": "GPICON",
         "selected_rgb565": "0x07e0", "idle_rgb565": "0x03e0",
         "selected_icon": "icon1-selected.png", "idle_icon": "icon1-idle.png",
         "evop": "NEWTEST.evop"}]}
    (output / "registry.json").write_text(json.dumps(registry) + "\n")
    build_registry(output / "registry.json", output)
    icon_sources = ((output / "CTICON.py").read_bytes(),
                    (output / "GPICON.py").read_bytes())
    assets = tuple(convert(source)[:2] for source in icon_sources)
    for source in icon_sources:
        damaged = bytearray(source)
        damaged[-3] = ord("0") if damaged[-3] != ord("0") else ord("1")
        try:
            convert(bytes(damaged))
        except ValueError:
            pass
        else:
            raise RuntimeError("changed EVIC source passed CRC/shape guard")
    opts = dict(runner=True, restore_15=True,
                checkpoint_manifest=FIXTURE_MANIFEST, stub_gcfixc=True,
                retire_gcfixe_prefix_fnv=0x1bf73b83)
    physical_data, _, _ = build_boot_record(output / "physical", **opts)
    physical_data = physical_data[:20] + b"GCFIXC\0\0" + physical_data[28:]
    if sha(physical_data) != DEFAULT_DATA_SHA:
        raise RuntimeError("default physical GCFIXC builder bytes changed")
    gd23 = (physical_v7.PACKAGE / "GCFIXD.data.bin").read_bytes()[23 * 256:24 * 256]
    if (len(gd23) != 256 or sha(gd23) != PINNED_GD23_SHA or
            physical_v7.package()["by_index"][23]["content_sha256"] != PINNED_GD23_SHA):
        raise RuntimeError("pinned physical GD23 bytes changed")
    guest_data, _, manifest = build_boot_record(
        output / "guest", home18_guest=True, home18_guest_icons=icon_sources,
        home18_guest_titles=("COLOR TOGGLE", "GREEN PANEL"), **opts)
    guest_data = guest_data[:20] + b"GCFIXC\0\0" + guest_data[28:]
    flash = output / "working.flash"
    flash.write_bytes(stage_record(original, guest_data))
    for name in ("COLTOG", "NEWTEST"):
        send(output, name, sender, bundle, flash, output / f"{name}.py",
             name, "--archive")
    guest_menu = output / "program_menu_guest.c"
    guest_menu.write_text("#define EVO_HOME18_GUEST 1\n" +
                          (ROOT / "sdk/examples/program_menu.c").read_text())
    build_program(guest_menu, output / "EVOMENU.evop",
                  output / "EVOMENU.py", linked=True)
    package_carrier("EVOMENU", output)
    for name in ("EVOMENU", "CTICON", "GPICON", "EVOREG"):
        send(output, name, sender, bundle, flash, output / f"{name}.8py2",
             name, "--native-file")
    installed = flash.read_bytes()
    for name, source in zip(("CTICON", "GPICON"), icon_sources):
        found = [e for e in entries(installed) if e.name == name and e.status == 255]
        if (len(found) != 1 or found[0].type_id != 17 or
                python_source(installed, found[0]) != source.replace(b"\r\n", b"\n")):
            raise RuntimeError(f"{name} Archive EVIC source differs from built art")
    baseline = active_hashes(installed)
    home, _ = guest_run(output, "home", cli, bundle, flash)
    assert_home(cli, bundle, flash, home)
    art = {"before_gc": check_art(output, "before-gc", cli, bundle,
                                   flash, home, 0, assets)}
    programs = {"before_gc": assert_dispatch(output, "before-gc", cli,
                                               bundle, flash, home, 0)}
    menu, menu_screen = guest_run(
        output, "gc-menu", cli, bundle, flash, home,
        keys="2nd 0 " + "down " * 94 + "enter enter wait=300",
        cycles=2400000000)
    if sha(menu_screen.read_bytes()) != GC_MENU_SHA256:
        raise RuntimeError("GC menu changed")
    _, done_screen = guest_run(output, "gc-done", cli, bundle, flash, menu,
                               keys="down enter wait=1000", cycles=1000000000)
    compacted = flash.read_bytes()
    if (sha(done_screen.read_bytes()) != GC_DONE_SHA256 or
            active_hashes(compacted) != baseline or compacted[SIGNED] != installed[SIGNED]):
        raise RuntimeError("GC changed active Archive payloads or signed images")
    home_gc, _ = guest_run(output, "home-gc", cli, bundle, flash)
    assert_home(cli, bundle, flash, home_gc)
    art["after_gc"] = check_art(output, "after-gc", cli, bundle,
                                flash, home_gc, 0, assets)
    programs["after_gc"] = assert_dispatch(output, "after-gc", cli,
                                            bundle, flash, home_gc, 0)
    previous = home_gc
    for stage, keys, cycles, resets in (
            ("memory", "wait=2500 2nd toggle wait=500", 850000000, 0),
            ("reset_menu", "7 wait=500", 300000000, 0),
            ("confirm", "1 wait=500", 300000000, 0),
            ("cleared", "2 wait=1000", 600000000, 1),
            ("home", "enter wait=300", 300000000, 1)):
        previous, screen = guest_run(output, f"reset-{stage}", cli, bundle,
                                     flash, previous, keys=keys, cycles=cycles,
                                     resets=resets)
        if sha(screen.read_bytes()) != SCREENS[stage]:
            raise RuntimeError(f"Reset RAM changed {stage} screen")
    assert_home(cli, bundle, flash, previous)
    art["after_reset"] = check_art(output, "after-reset", cli, bundle,
                                    flash, previous, 1, assets)
    programs["after_reset"] = assert_dispatch(output, "after-reset", cli,
                                               bundle, flash, previous, 1)
    _, apps_screen = guest_run(output, "apps-after-reset", cli, bundle,
                               flash, output / "after-reset-art-second.state",
                               keys=APPS_KEYS, cycles=2200000000, resets=1)
    if sha(apps_screen.read_bytes()) != FIXED_APPS_LIST_SHA256:
        raise RuntimeError("Apps list changed after second Home focus")
    cold, _ = guest_run(output, "cold-after-reset", cli, bundle, flash)
    assert_home(cli, bundle, flash, cold)
    art["cold_after_reset"] = check_art(output, "cold-after-reset", cli,
                                         bundle, flash, cold, 0, assets)
    programs["cold_after_reset"] = assert_dispatch(
        output, "cold-after-reset", cli, bundle, flash, cold, 0)
    if active_hashes(flash.read_bytes()) != baseline or flash.read_bytes()[SIGNED] != original[SIGNED]:
        raise RuntimeError("final active Archive or signed bytes changed")
    result = {"physical_gcfixc_data_sha256": DEFAULT_DATA_SHA,
              "physical_gd23_block_sha256": PINNED_GD23_SHA,
              "guest_data_sha256": sha(guest_data),
              "guest_record_bytes": len(guest_data),
              "evic_sha256": [sha(x) for x in icon_sources],
              "home_asset_sha256": manifest["home18_art_sha256"],
              "art_screens": art, "program_screens": programs,
              "gc_reset_cold_apps_and_hashes": True,
              "scope": "host-converted EVIC assets in a disposable GCFIXC replacement; no hardware",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
