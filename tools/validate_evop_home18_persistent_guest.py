"""Validate the source-built 18-tile EVOP alias in disposable guest flash.

This deliberately overlays one copied GCFIXC record. It is not a transfer
package or a calculator-side installation procedure.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from PIL import Image

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_checkpoint_append_probe import FIXTURE_MANIFEST
from build_evo_program import build as build_program
from build_evop_registry import build as build_registry
from build_gc_boot_record import build as build_boot_record
from evo_sdk import package_carrier
from home_icon import decode as decode_home_icon, example_icon
from probe_apps_menu_regression import KEYS as APPS_KEYS, FIXED_APPS_LIST_SHA256
from probe_evop_home18_dispatch_guest import send
from probe_launcher_capacity import read_ram
from validate_archive_wrap import run
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256
from validate_ram_reset_menu import SCREENS
from validate_resident_stage_gc import active_hashes


SOURCE = ROOT / ".build/v7-dual-icon-lifecycle-5gihufbv/after-gc.flash"
SOURCE_SHA = "a83a70716f9657200ecfef17f8fb3473c0fd2ec22713ee814ced6e8f1832e5ac"
DEFAULT_DATA_SHA = "bfc9624bc997d9a5e4c32fcc44a8c7ea72968eb91b069c3b40513fd5a0a913ba"
SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def guest_run(output: Path, label: str, cli: Path, bundle: Path, flash: Path,
              before: Path | None = None, *, keys: str = "wait=300",
              cycles: int = 700000000, resets: int = 0) -> tuple[Path, Path]:
    state, screen = output / f"{label}.state", output / f"{label}.png"
    args = [str(cli), "run", str(bundle), "--flash-file", str(flash)]
    if before is not None:
        args.extend(("--load-state", str(before)))
    args.extend(("--keys", keys, "--max-cycles", str(cycles),
                 "--save-state", str(state), "--screenshot", str(screen)))
    report = run(output / f"{label}.txt", *args)
    if f"resets: {resets} " not in report:
        raise RuntimeError(f"{label}: unexpected reset count")
    return state, screen


def assert_home(cli: Path, bundle: Path, flash: Path, state: Path) -> None:
    ram = read_ram(cli, bundle, flash, state,
                   {"source_count": (0x200a74f0, 2),
                    "grid": (0x200e6508, 8),
                    "tick": (0x2014003c, 4),
                    "runner": (0x20160000, 16)})
    if (ram["source_count"] != b"\x12\0" or
            ram["grid"][:2] != b"\x12\0" or
            ram["grid"][4:] != b"\x02\0\x05\0" or
            ram["tick"] != b"\x01\x08\x14\x20" or
            ram["runner"][:4] != b"\x2d\xe9\xf7\x4f"):
        raise RuntimeError("source-built 18-tile Home hook did not load")


def assert_dispatch(output: Path, prefix: str, cli: Path, bundle: Path,
                    flash: Path, home: Path, resets: int) -> dict[str, str]:
    result = {}
    for label, keys, point, color in (
            ("COLTOG", "down down down down wait=300 enter wait=300",
             (150, 80), (0, 255, 255)),
            ("NEWTEST", "down down down down right wait=300 enter wait=300",
             (10, 10), (0, 255, 0))):
        _, screen = guest_run(output, f"{prefix}-{label}", cli, bundle, flash,
                              home, keys=keys, cycles=400000000, resets=resets)
        if Image.open(screen).convert("RGB").getpixel(point) != color:
            raise RuntimeError(f"{prefix}: {label} did not launch")
        result[label] = sha(screen.read_bytes())
    if result["COLTOG"] == result["NEWTEST"]:
        raise RuntimeError("two Home tiles rendered the same carrier")
    return result


def assert_art(output: Path, prefix: str, cli: Path, bundle: Path,
               flash: Path, home: Path, resets: int) -> dict[str, str]:
    palette, pixels = decode_home_icon(example_icon())
    result = {}
    for label, keys, selected in (
            ("first", "down down down down wait=300", 16),
            ("second", "down down down down right wait=300", 17)):
        state, screen = guest_run(output, f"{prefix}-icon-{label}", cli, bundle,
                                  flash, home, keys=keys, cycles=400000000,
                                  resets=resets)
        image = Image.open(screen).convert("RGB")
        title_addr, title_text = ((0x20140640, b"EvoColor\0") if selected == 16
                                  else (0x20163980, b"GreenPanel\0"))
        title = read_ram(cli, bundle, flash, state,
                         {"pointer": (0x2013f2ac, 4),
                          "text": (title_addr, 12)})
        if (int.from_bytes(title["pointer"], "little") != title_addr or
                not title["text"].startswith(title_text)):
            raise RuntimeError(f"{prefix}: {label} Home title did not follow focus")
        for tile, origin_x in ((16, 23), (17, 93)):
            for at, index in enumerate(pixels):
                if tile == 16:
                    color = (0x07ff if selected == 16 else 0x035a) if index == 1 else palette[index]
                else:
                    color = (0x07e0 if selected == 17 else 0x03e0) if index == 2 else palette[0]
                expected = (((color >> 11) << 3) | ((color >> 13) & 7),
                            (((color >> 5) & 63) << 2) | ((color >> 9) & 3),
                            ((color & 31) << 3) | ((color >> 2) & 7))
                if image.getpixel((origin_x + at % 64, 167 + at // 64)) != expected:
                    raise RuntimeError(f"{prefix}: {label} tile {tile} art differs at {at}")
        result[label] = sha(screen.read_bytes())
        result[label + "_title_crop"] = sha(image.crop((100, 0, 220, 20)).tobytes())
        if label == "second":
            idle, idle_screen = guest_run(output, f"{prefix}-icon-idle", cli,
                                          bundle, flash, state, keys="wait=3000",
                                          cycles=400000000, resets=resets)
            stable = Image.open(idle_screen).convert("RGB")
            for y in range(167, 231):
                for x in range(23, 159):
                    if stable.getpixel((x, y)) != image.getpixel((x, y)):
                        raise RuntimeError(f"{prefix}: idle icon flickered")
            result["idle"] = sha(idle_screen.read_bytes())
    if result["first_title_crop"] == result["second_title_crop"]:
        raise RuntimeError(f"{prefix}: Home labels did not differ")
    return result


def main() -> None:
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA:
        raise RuntimeError("pinned emulator-only source fixture changed")
    matches = [e for e in entries(source) if e.name == "GCFIXC" and e.status == 255]
    if len(matches) != 1 or matches[0].length != 6144:
        raise RuntimeError("missing unique active GCFIXC")
    old = matches[0]
    if sha(source[16 + old.data:16 + old.header]) != DEFAULT_DATA_SHA:
        raise RuntimeError("source hook data changed")
    output = Path(tempfile.mkdtemp(prefix="evop-home18-persistent-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(SOURCE, flash)
    opts = dict(runner=True, restore_15=True,
                checkpoint_manifest=FIXTURE_MANIFEST, stub_gcfixc=True,
                retire_gcfixe_prefix_fnv=0x1bf73b83)
    default_data, _, _ = build_boot_record(output / "default", **opts)
    default_data = default_data[:20] + b"GCFIXC\0\0" + default_data[28:]
    if sha(default_data) != DEFAULT_DATA_SHA:
        raise RuntimeError("default physical builder bytes changed")
    guest_data, _, meta = build_boot_record(output / "guest", home18_guest=True, **opts)
    guest_data = guest_data[:20] + b"GCFIXC\0\0" + guest_data[28:]
    image = bytearray(source)
    image[16 + old.data:16 + old.header] = guest_data
    flash.write_bytes(image)
    if (bytes(image)[SIGNED] != source[SIGNED] or
            any(image[16 + e.data:16 + e.header + 44] !=
                source[16 + e.data:16 + e.header + 44]
                for e in entries(source) if e != old)):
        raise RuntimeError("overlay changed other archived data or signed images")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    for name, example in (("COLTOG", "color_toggle.c"),
                          ("NEWTEST", "green_panel.c")):
        build_program(ROOT / "sdk/examples" / example,
                      output / f"{name}.evop", output / f"{name}.py")
        send(output, name, sender, bundle, flash,
             output / f"{name}.py", name, "--archive")
    guest_source = output / "program_menu_guest.c"
    guest_source.write_text("#define EVO_HOME18_GUEST 1\n" +
                            (ROOT / "sdk/examples/program_menu.c").read_text())
    build_program(guest_source, output / "EVOMENU.evop",
                  output / "EVOMENU.py", linked=True)
    package_carrier("EVOMENU", output)
    send(output, "EVOMENU", sender, bundle, flash,
         output / "EVOMENU.8py2", "EVOMENU", "--native-file")
    registry = {"programs": [
        {"name": "COLTOG", "title": "COLOR TOGGLE", "icon": "CTICON",
         "selected_rgb565": "0x07ff", "idle_rgb565": "0x035a", "evop": "COLTOG.evop"},
        {"name": "NEWTEST", "title": "GREEN PANEL", "icon": "GPICON",
         "selected_rgb565": "0x07e0", "idle_rgb565": "0x03e0", "evop": "NEWTEST.evop"}]}
    (output / "registry.json").write_text(json.dumps(registry) + "\n")
    build_registry(output / "registry.json", output)
    send(output, "EVOREG", sender, bundle, flash,
         output / "EVOREG.8py2", "EVOREG", "--native-file")
    installed = flash.read_bytes()
    baseline = active_hashes(installed)
    home, _ = guest_run(output, "home", cli, bundle, flash)
    assert_home(cli, bundle, flash, home)
    selected, _ = guest_run(output, "focus-tile", cli, bundle, flash, home,
                            keys="down down down down wait=300", cycles=400000000)
    moved, _ = guest_run(output, "focus-away", cli, bundle, flash, selected,
                         keys="up wait=300", cycles=400000000)
    focus = read_ram(cli, bundle, flash, moved,
                     {"selection": (0x200e6504, 2), "origin": (0x2014050c, 4)})
    if (int.from_bytes(focus["selection"], "little") != 12 or
            focus["origin"] != b"\0" * 4):
        raise RuntimeError("stale Home selection was not cleared")
    art = {"before_gc": assert_art(output, "before-gc", cli, bundle,
                                    flash, home, 0)}
    screens = {"before_gc": assert_dispatch(output, "before-gc", cli, bundle,
                                              flash, home, 0)}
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
        raise RuntimeError("GC failed or changed active Archive/signed content")
    home_gc, _ = guest_run(output, "home-gc", cli, bundle, flash)
    assert_home(cli, bundle, flash, home_gc)
    art["after_gc"] = assert_art(output, "after-gc", cli, bundle, flash, home_gc, 0)
    screens["after_gc"] = assert_dispatch(output, "after-gc", cli, bundle,
                                           flash, home_gc, 0)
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
            raise RuntimeError(f"Reset RAM screen changed at {stage}")
    assert_home(cli, bundle, flash, previous)
    art["after_reset"] = assert_art(output, "after-reset", cli, bundle,
                                     flash, previous, 1)
    _, focused_apps_screen = guest_run(
        output, "apps-from-second-focus", cli, bundle, flash,
        output / "after-reset-icon-second.state", keys=APPS_KEYS,
        cycles=2200000000, resets=1)
    if sha(focused_apps_screen.read_bytes()) != FIXED_APPS_LIST_SHA256:
        raise RuntimeError("Apps list changed after focusing second Home tile")
    screens["after_reset"] = assert_dispatch(output, "after-reset", cli, bundle,
                                              flash, previous, 1)
    _, apps_screen = guest_run(output, "apps-after-reset", cli, bundle, flash,
                               previous, keys=APPS_KEYS, cycles=2200000000,
                               resets=1)
    if sha(apps_screen.read_bytes()) != FIXED_APPS_LIST_SHA256:
        raise RuntimeError("Apps list failed after GC and Reset RAM")
    cold, _ = guest_run(output, "cold-after-reset", cli, bundle, flash)
    assert_home(cli, bundle, flash, cold)
    art["cold_after_reset"] = assert_art(output, "cold-after-reset", cli,
                                          bundle, flash, cold, 0)
    screens["cold_after_reset"] = assert_dispatch(
        output, "cold-after-reset", cli, bundle, flash, cold, 0)
    if active_hashes(flash.read_bytes()) != baseline or flash.read_bytes()[SIGNED] != source[SIGNED]:
        raise RuntimeError("final active Archive or signed images changed")
    summary = {"default_physical_data_sha256": DEFAULT_DATA_SHA,
               "guest_data_sha256": sha(guest_data),
               "tick_bytes": meta["tick_bytes"], "runner_bytes": meta["runner_bytes"],
               "screens": screens, "home_icon_screens": art,
               "gc_reset_cold_and_apps_list": True,
               "archive_and_signed_images_preserved_after_overlay": True,
               "scope": "disposable emulator overlay only; no physical installer",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
