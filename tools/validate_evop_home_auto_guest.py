"""Exercise one combined EVIC icon and automatic EVOP hook on copied flash.

The hook is host-seeded in this first integration control. All USB transfers
and OS actions run inside the emulator; no physical port is opened.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_evo_program import build as build_program
from build_evop_home_auto_guest import build as build_hook
from build_v7_stage_resume_evop_guest import build as build_carrier
from evo_sdk import package_carrier
from evop_home_evic import convert
from probe_apps_menu_regression import KEYS as APPS_KEYS, FIXED_APPS_LIST_SHA256
from probe_evop_home18_dispatch_guest import send
from validate_evop_home18_persistent_guest import (assert_dispatch, assert_home,
                                                    guest_run)
from validate_evop_home_runtime_guest import registry
from validate_evop_home18_evic_guest import check_art
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256
from validate_resident_stage_gc import active_hashes
from validate_v7_single_stage_resume_guest import (active, free_header, marker,
                                                    reset_and_auto_open)
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256


SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def seed(source: bytes, data: bytes, header: bytes) -> bytes:
    old = active(source, "GCFIXC")
    evrst = active(source, "EVRST")
    target_header = evrst.data - 44
    target_data = target_header - len(data)
    if (old.length != 6144 or len(header) != 44 or
            source[16 + target_data:16 + target_header + 44] !=
            b"\xff" * (len(data) + 44)):
        raise RuntimeError("combined hook target is not the pinned erased span")
    image = bytearray(source)
    image[16 + target_data:16 + target_header] = data
    image[16 + target_header:16 + target_header + 44] = header
    image[16 + old.header + 4] = 0
    found = active(image, "GCFIXC")
    if found.length != len(data) or image[SIGNED] != source[SIGNED]:
        raise RuntimeError("combined hook seed differs")
    return bytes(image)


def main() -> dict:
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("pinned copied source flash differs")
    output = Path(tempfile.mkdtemp(prefix="evop-home-auto-", dir=ROOT / ".build"))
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
    live_assets = tuple(convert((live / f"{name}.py").read_bytes())[:2]
                        for name in ("CTICON", "GPICON"))
    hook, header, hook_manifest = build_hook(output / "hook", fallback_sources)
    if len(hook) != 14080 or struct.unpack_from("<I", header, 16)[0] != len(hook):
        raise RuntimeError("combined hook shape differs")
    carrier = build_carrier(output / "package", hook_data=hook)
    if carrier["carrier_archive_length"] != hook_manifest["carrier_length"]:
        raise RuntimeError("combined helper and carrier lengths differ")
    flash = output / "working.flash"
    flash.write_bytes(seed(source, hook, header))
    for name in ("COLTOG", "NEWTEST"):
        send(output, name, sender, bundle, flash,
             fallback / f"{name}.py", name, "--archive")
    menu_source = output / "program_menu_guest.c"
    menu_source.write_text("#define EVO_HOME18_GUEST 1\n"
                           "#define EVO_AUTO_EVCOMP_GUEST 1\n" +
                           (ROOT / "sdk/examples/program_menu.c").read_text())
    build_program(menu_source, output / "EVOMENU.evop",
                  output / "EVOMENU.py", linked=True)
    package_carrier("EVOMENU", output)
    send(output, "EVOMENU", sender, bundle, flash,
         output / "EVOMENU.8py2", "EVOMENU", "--native-file")
    for name in ("CTICON", "GPICON", "EVOREG"):
        send(output, name, sender, bundle, flash,
             live / f"{name}.8py2", name, "--native-file")
    for name in ("EVCKPB", "EVCOMP"):
        send(output, name, sender, bundle, flash,
             output / "package" / f"{name}.py", name, "--archive")
    installed = flash.read_bytes()
    if (active(installed, "GCFIXC").length != len(hook) or
            active(installed, "EVCOMP").length != carrier["carrier_archive_length"] or
            marker(installed)[1] != ord("1") or installed[SIGNED] != source[SIGNED]):
        raise RuntimeError("guest transfers changed hook or marker")
    baseline = active_hashes(installed)
    home, _ = guest_run(output, "home", cli, bundle, flash)
    assert_home(cli, bundle, flash, home)
    art = check_art(output, "combined-initial", cli, bundle, flash,
                    home, 0, live_assets)
    programs = assert_dispatch(output, "combined-initial", cli, bundle,
                               flash, home, 0)
    if active_hashes(flash.read_bytes()) != baseline:
        raise RuntimeError("combined cold Home changed active Archive")
    armed = bytearray(flash.read_bytes())
    address, value = marker(armed)
    if value != ord("1"):
        raise RuntimeError("combined EVRST arming state differs")
    armed[16 + address] = ord("0")
    flash.write_bytes(armed)
    target = free_header(armed) - 12288
    gd = active(source, "GCFIXD")
    stage = source[16 + gd.data:16 + gd.data + 256]
    screens = reset_and_auto_open(output, "combined-auto", cli, bundle, flash)
    after = flash.read_bytes()
    if (marker(after)[1] != ord(" ") or
            after[16 + target:16 + target + 256] != stage or
            after[SIGNED] != source[SIGNED]):
        raise RuntimeError("combined hook failed to resume GD00")
    cold, _ = guest_run(output, "after-auto-cold", cli, bundle, flash)
    assert_home(cli, bundle, flash, cold)
    after_art = check_art(output, "combined-after-auto", cli, bundle,
                          flash, cold, 0, live_assets)
    after_programs = assert_dispatch(output, "combined-after-auto", cli,
                                     bundle, flash, cold, 0)
    after_auto = flash.read_bytes()
    completed_hashes = active_hashes(after_auto)
    if after_auto[SIGNED] != source[SIGNED]:
        raise RuntimeError("automatic stage changed signed images")
    gc_menu, gc_menu_screen = guest_run(
        output, "combined-gc-menu", cli, bundle, flash, cold,
        keys="2nd 0 " + "down " * 94 + "enter enter wait=300",
        cycles=2400000000)
    if sha(gc_menu_screen.read_bytes()) != GC_MENU_SHA256:
        raise RuntimeError("combined GarbageCollect menu differs")
    _, gc_done_screen = guest_run(
        output, "combined-gc-done", cli, bundle, flash, gc_menu,
        keys="down enter wait=1000", cycles=1000000000)
    compacted = flash.read_bytes()
    if (sha(gc_done_screen.read_bytes()) != GC_DONE_SHA256 or
            active_hashes(compacted) != completed_hashes or
            compacted[SIGNED] != source[SIGNED] or
            marker(compacted)[1] != ord(" ")):
        raise RuntimeError("combined GarbageCollect changed active records or marker")
    after_gc, _ = guest_run(output, "combined-after-gc-home", cli, bundle, flash)
    assert_home(cli, bundle, flash, after_gc)
    gc_art = check_art(output, "combined-after-gc", cli, bundle, flash,
                       after_gc, 0, live_assets)
    gc_programs = assert_dispatch(output, "combined-after-gc", cli,
                                  bundle, flash, after_gc, 0)
    _, apps_screen = guest_run(
        output, "combined-after-gc-apps", cli, bundle, flash,
        output / "combined-after-gc-art-second.state",
        keys=APPS_KEYS, cycles=2200000000)
    if (sha(apps_screen.read_bytes()) != FIXED_APPS_LIST_SHA256 or
            active_hashes(flash.read_bytes()) != completed_hashes or
            flash.read_bytes()[SIGNED] != source[SIGNED]):
        raise RuntimeError("combined Apps list or persistent data differs")
    final_cold, _ = guest_run(output, "combined-final-cold", cli, bundle, flash)
    assert_home(cli, bundle, flash, final_cold)
    final_art = check_art(output, "combined-final-cold", cli, bundle, flash,
                          final_cold, 0, live_assets)
    if (marker(flash.read_bytes())[1] != ord(" ") or
            active_hashes(flash.read_bytes()) != completed_hashes):
        raise RuntimeError("combined cold boot rewrote completed stage")
    result = {"scope": "host-seeded combined guest hook; no hardware",
              "output": str(output), "hook": hook_manifest,
              "carrier_length": carrier["carrier_archive_length"],
              "before_art": art, "before_programs": programs,
              "auto_screens": screens, "after_art": after_art,
              "after_programs": after_programs, "after_gc_art": gc_art,
              "after_gc_programs": gc_programs,
              "final_cold_art": final_art,
              "gc_apps_cold_active_hashes_preserved": True,
              "signed_unchanged": True}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
