"""Disposable guest check for Archive-resident Home EVIC icon selection.

The source-built hook embeds fallback art A. Guest USB sends independent art B
as EVIC/1 variables. A cold boot must render B, proving the boot hook reads
Archive rather than merely replaying its embedded art.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from PIL import Image

from archive_checkpoint_scan import entries, python_source
from audit_launcher_registry import ROOT, audit
from build_evo_program import build as build_program
from build_evop_registry import build as build_registry
from build_evop_home_runtime_guest import build as build_hook
from evo_sdk import package_carrier
from evop_home_evic import convert
from home_icon import rgb565, rgb888
from probe_apps_menu_regression import KEYS as APPS_KEYS, FIXED_APPS_LIST_SHA256
from probe_evop_home18_dispatch_guest import send
from validate_evop_home18_evic_guest import (SOURCE, SOURCE_SHA, SIGNED,
                                              check_art, make_icon_pngs,
                                              stage_record)
from validate_evop_home18_persistent_guest import (assert_dispatch, assert_home,
                                                  guest_run)
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256
from validate_ram_reset_menu import SCREENS
from validate_resident_stage_gc import active_hashes


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def registry(directory: Path, colors: tuple[tuple[int, int], tuple[int, int]]) -> None:
    make_icon_pngs(directory)
    originals = ((0x07ff, 0x035a), (0x07e0, 0x03e0))
    for index in range(2):
        for state, offset in (("selected", 0), ("idle", 1)):
            path = directory / f"icon{index}-{state}.png"
            image = Image.open(path).convert("RGB")
            flat = (image.get_flattened_data() if hasattr(image, "get_flattened_data")
                    else image.getdata())
            pixels = [rgb888(colors[index][offset]) if rgb565(color) ==
                      originals[index][offset] else color
                      for color in flat]
            image.putdata(pixels)
            image.save(path)
    config = {"programs": [
        {"name": "COLTOG", "title": "COLOR TOGGLE", "icon": "CTICON",
         "selected_rgb565": f"0x{colors[0][0]:04x}",
         "idle_rgb565": f"0x{colors[0][1]:04x}",
         "selected_icon": "icon0-selected.png", "idle_icon": "icon0-idle.png",
         "evop": "COLTOG.evop"},
        {"name": "NEWTEST", "title": "GREEN PANEL", "icon": "GPICON",
         "selected_rgb565": f"0x{colors[1][0]:04x}",
         "idle_rgb565": f"0x{colors[1][1]:04x}",
         "selected_icon": "icon1-selected.png", "idle_icon": "icon1-idle.png",
         "evop": "NEWTEST.evop"}]}
    (directory / "registry.json").write_text(json.dumps(config) + "\n")
    build_registry(directory / "registry.json", directory)


def main() -> None:
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA:
        raise RuntimeError("pinned disposable source flash changed")
    output = Path(tempfile.mkdtemp(prefix="evop-home-runtime-", dir=ROOT / ".build"))
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    fallback = output / "fallback"
    live = output / "live"
    fallback.mkdir()
    live.mkdir()
    for name, example in (("COLTOG", "color_toggle.c"),
                          ("NEWTEST", "green_panel.c")):
        build_program(ROOT / "sdk/examples" / example,
                      fallback / f"{name}.evop", fallback / f"{name}.py")
        shutil.copyfile(fallback / f"{name}.evop", live / f"{name}.evop")
    registry(fallback, ((0x07ff, 0x035a), (0x07e0, 0x03e0)))
    registry(live, ((0xf81f, 0x8010), (0xfd20, 0x8280)))
    fallback_sources = ((fallback / "CTICON.py").read_bytes(),
                        (fallback / "GPICON.py").read_bytes())
    live_sources = ((live / "CTICON.py").read_bytes(),
                    (live / "GPICON.py").read_bytes())
    fallback_assets = tuple(convert(source)[:2] for source in fallback_sources)
    live_assets = tuple(convert(source)[:2] for source in live_sources)
    if fallback_assets == live_assets:
        raise RuntimeError("live EVIC art does not differ from compiled fallback")
    hook, _, hook_manifest = build_hook(output / "hook", fallback_sources)
    hook = hook[:20] + b"GCFIXC\0\0" + hook[28:]
    flash = output / "working.flash"
    flash.write_bytes(stage_record(source, hook))
    for name in ("COLTOG", "NEWTEST"):
        send(output, name, sender, bundle, flash,
             fallback / f"{name}.py", name, "--archive")
    menu_source = output / "program_menu_guest.c"
    menu_source.write_text("#define EVO_HOME18_GUEST 1\n" +
                           (ROOT / "sdk/examples/program_menu.c").read_text())
    build_program(menu_source, output / "EVOMENU.evop",
                  output / "EVOMENU.py", linked=True)
    package_carrier("EVOMENU", output)
    send(output, "EVOMENU", sender, bundle, flash,
         output / "EVOMENU.8py2", "EVOMENU", "--native-file")
    for name in ("CTICON", "GPICON", "EVOREG"):
        send(output, name, sender, bundle, flash,
             live / f"{name}.8py2", name, "--native-file")
    installed = flash.read_bytes()
    for name, expected in zip(("CTICON", "GPICON"), live_sources):
        found = [item for item in entries(installed)
                 if item.name == name and item.status == 255]
        if (len(found) != 1 or found[0].type_id != 17 or
                python_source(installed, found[0]) != expected.replace(b"\r\n", b"\n")):
            raise RuntimeError(f"guest Archive {name} differs from transferred source")
    baseline = active_hashes(installed)
    home, _ = guest_run(output, "home", cli, bundle, flash)
    assert_home(cli, bundle, flash, home)
    art = check_art(output, "runtime-initial", cli, bundle, flash,
                    home, 0, live_assets)
    programs = assert_dispatch(output, "runtime-initial", cli, bundle,
                               flash, home, 0)
    if active_hashes(flash.read_bytes()) != baseline or flash.read_bytes()[SIGNED] != source[SIGNED]:
        raise RuntimeError("cold runtime EVIC boot changed persistent flash")

    # The guest OS removes the archived EVIC file. One missing member of the
    # pair must restore both source-built fallback icons on the next boot.
    send(output, "delete-CTICON", sender, bundle, flash,
         live / "CTICON.8py2", "CTICON", "--delete-native")
    missing, _ = guest_run(output, "missing-cticon", cli, bundle, flash)
    assert_home(cli, bundle, flash, missing)
    missing_art = check_art(output, "missing-cticon", cli, bundle, flash,
                            missing, 0, fallback_assets)
    if [item for item in entries(flash.read_bytes())
            if item.name == "CTICON" and item.status == 255]:
        raise RuntimeError("guest delete left CTICON active")

    # Install a third accent pair without rebuilding the resident hook.
    # Update the registry alongside the icon so the shared picker agrees.
    live2 = output / "live2"
    live2.mkdir()
    for name in ("COLTOG", "NEWTEST"):
        shutil.copyfile(live / f"{name}.evop", live2 / f"{name}.evop")
    registry(live2, ((0xf800, 0x8000), (0xfd20, 0x8280)))
    send(output, "replace-CTICON", sender, bundle, flash,
         live2 / "CTICON.8py2", "CTICON", "--native-file")
    send(output, "delete-EVOREG", sender, bundle, flash,
         live / "EVOREG.8py2", "EVOREG", "--delete-native")
    send(output, "replace-EVOREG", sender, bundle, flash,
         live2 / "EVOREG.8py2", "EVOREG", "--native-file")
    replacement_assets = (convert((live2 / "CTICON.py").read_bytes())[:2],
                          live_assets[1])
    replacement_source = (live2 / "CTICON.py").read_bytes().replace(b"\r\n", b"\n")
    replaced_flash = flash.read_bytes()
    active_icon = [item for item in entries(replaced_flash)
                   if item.name == "CTICON" and item.status == 255]
    if (len(active_icon) != 1 or
            python_source(replaced_flash, active_icon[0]) != replacement_source):
        raise RuntimeError("replacement CTICON Archive source differs")
    replacement_baseline = active_hashes(replaced_flash)
    replaced, _ = guest_run(output, "replaced-home", cli, bundle, flash)
    assert_home(cli, bundle, flash, replaced)
    replacement_art = {"before_gc": check_art(
        output, "replaced-before-gc", cli, bundle, flash,
        replaced, 0, replacement_assets)}
    replacement_programs = {"before_gc": assert_dispatch(
        output, "replaced-before-gc", cli, bundle, flash, replaced, 0)}

    menu, menu_screen = guest_run(
        output, "gc-menu", cli, bundle, flash, replaced,
        keys="2nd 0 " + "down " * 94 + "enter enter wait=300",
        cycles=2400000000)
    if sha(menu_screen.read_bytes()) != GC_MENU_SHA256:
        raise RuntimeError("GarbageCollect menu differs")
    _, done_screen = guest_run(output, "gc-done", cli, bundle, flash, menu,
                               keys="down enter wait=1000", cycles=1000000000)
    compacted = flash.read_bytes()
    if (sha(done_screen.read_bytes()) != GC_DONE_SHA256 or
            active_hashes(compacted) != replacement_baseline or
            compacted[SIGNED] != source[SIGNED]):
        raise RuntimeError("GarbageCollect changed active Archive or signed bytes")
    after_gc, _ = guest_run(output, "after-gc-home", cli, bundle, flash)
    assert_home(cli, bundle, flash, after_gc)
    replacement_art["after_gc"] = check_art(
        output, "replaced-after-gc", cli, bundle, flash,
        after_gc, 0, replacement_assets)
    replacement_programs["after_gc"] = assert_dispatch(
        output, "replaced-after-gc", cli, bundle, flash, after_gc, 0)

    previous = after_gc
    for stage, keys, cycles, resets in (
            ("memory", "wait=2500 2nd toggle wait=500", 850000000, 0),
            ("reset_menu", "7 wait=500", 300000000, 0),
            ("confirm", "1 wait=500", 300000000, 0),
            ("cleared", "2 wait=1000", 600000000, 1),
            ("home", "enter wait=300", 300000000, 1)):
        previous, screen = guest_run(output, f"reset-{stage}", cli, bundle,
                                     flash, previous, keys=keys, cycles=cycles,
                                     resets=resets)
        if stage != "home" and sha(screen.read_bytes()) != SCREENS[stage]:
            raise RuntimeError(f"Reset RAM changed {stage} screen")
    assert_home(cli, bundle, flash, previous)
    replacement_art["after_reset"] = check_art(
        output, "replaced-after-reset", cli, bundle, flash,
        previous, 1, replacement_assets)
    cold, _ = guest_run(output, "cold-after-reset", cli, bundle, flash)
    assert_home(cli, bundle, flash, cold)
    replacement_art["cold_after_reset"] = check_art(
        output, "replaced-cold-after-reset", cli, bundle, flash,
        cold, 0, replacement_assets)
    _, apps_screen = guest_run(
        output, "apps-after-reset", cli, bundle, flash,
        output / "replaced-cold-after-reset-art-second.state",
        keys=APPS_KEYS, cycles=2200000000)
    if (sha(apps_screen.read_bytes()) != FIXED_APPS_LIST_SHA256 or
            active_hashes(flash.read_bytes()) != replacement_baseline or
            flash.read_bytes()[SIGNED] != source[SIGNED]):
        raise RuntimeError("final Apps list or persistent data differs")

    # A host-damaged EVIC source with a valid Archive header must be rejected
    # as a pair, retaining both fallback Home icons. This is a disposable
    # negative fixture, not an update command or a calculator write.
    damaged = bytearray(flash.read_bytes())
    active_icon = [item for item in entries(damaged)
                   if item.name == "CTICON" and item.status == 255][0]
    at = 16 + active_icon.data + 31 + 10
    if damaged[at] not in b"0123456789abcdef":
        raise RuntimeError("damaged EVIC control did not select a hex digit")
    damaged[at] = ord("0") if damaged[at] != ord("0") else ord("1")
    damaged_flash = output / "damaged.flash"
    damaged_flash.write_bytes(damaged)
    damaged_home, _ = guest_run(output, "damaged-home", cli, bundle,
                                damaged_flash)
    assert_home(cli, bundle, damaged_flash, damaged_home)
    damaged_art = check_art(output, "damaged-evic", cli, bundle,
                            damaged_flash, damaged_home, 0, fallback_assets)
    if damaged_flash.read_bytes()[SIGNED] != source[SIGNED]:
        raise RuntimeError("damaged EVIC control changed signed images")
    bad_wrapper = bytearray(flash.read_bytes())
    active_icon = [item for item in entries(bad_wrapper)
                   if item.name == "CTICON" and item.status == 255][0]
    bad_wrapper[16 + active_icon.data + 20] = ord("D")
    bad_wrapper_flash = output / "bad-wrapper.flash"
    bad_wrapper_flash.write_bytes(bad_wrapper)
    bad_wrapper_home, _ = guest_run(output, "bad-wrapper-home", cli, bundle,
                                    bad_wrapper_flash)
    assert_home(cli, bundle, bad_wrapper_flash, bad_wrapper_home)
    bad_wrapper_art = check_art(output, "bad-wrapper", cli, bundle,
                                bad_wrapper_flash, bad_wrapper_home, 0,
                                fallback_assets)
    if bad_wrapper_flash.read_bytes()[SIGNED] != source[SIGNED]:
        raise RuntimeError("bad-wrapper control changed signed images")
    original_records = [sha(source[16 + item.data:16 + item.header + 44])
                        for item in entries(source)
                        if item.status == 255 and item.name != "GCFIXC"]
    final_hashes = active_hashes(flash.read_bytes())
    if any(final_hashes[digest] == 0 for digest in original_records):
        raise RuntimeError("original user Archive record disappeared")
    result = {"scope": "disposable guest runtime Archive EVIC lookup; no hardware",
              "fallback_evic_sha256": [sha(x) for x in fallback_sources],
              "runtime_evic_sha256": [sha(x) for x in live_sources],
              "replacement_evic_sha256": sha((live2 / "CTICON.py").read_bytes()),
              "hook": hook_manifest, "art_screens": art,
              "program_screens": programs, "missing_pair_fallback": missing_art,
              "replacement_art": replacement_art,
              "replacement_programs": replacement_programs,
              "damaged_pair_fallback": damaged_art,
              "bad_wrapper_fallback": bad_wrapper_art,
              "gc_reset_cold_apps_and_hashes": True,
              "original_active_archive_records": len(original_records),
              "output": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
