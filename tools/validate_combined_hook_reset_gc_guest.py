"""Exercise automatic Reset RAM GD00 resume from a guest-installed GCFIXC.

Reads a completed validate_combined_hook_install_guest.py output directory,
then works only on a fresh copy of its flash inside .build. No physical port.
"""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from build_v7_stage_resume_evop_guest import (STAGE_FIRST_SHA256, STAGE_SOURCE_SHA256,
                                              build as build_carrier)
from probe_apps_menu_regression import KEYS as APPS_KEYS, FIXED_APPS_LIST_SHA256
from validate_archive_wrap import run
from validate_combined_hook_postflight_guest import icon_crop
from validate_evop_home18_persistent_guest import assert_home, guest_run
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256
from validate_resident_stage_gc import active_hashes
from validate_v7_single_stage_resume_guest import active, free_header, marker, reset_and_auto_open


HOOK = ROOT / ".build/evop-home-auto-t9qzk81l/hook"
HOOK_DATA_SHA256 = "de2d1611e1807d90b3a5a90978135ab80fc5f6ecbb1ffc51be35c4d82a333e4c"
SIGNED = slice(16 + 0x380000, 16 + 0x680000)
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def original_active_records(source: bytes) -> Counter[str]:
    return Counter(sha(source[16 + item.data:16 + item.header + 44])
                   for item in entries(source)
                   if item.status == 255 and item.name not in ("GCFIXC", "EVRST"))


def main(installer_output: Path) -> dict:
    completed = json.loads((installer_output / "summary.json").read_text())
    if (completed.get("stage_count") != 43 or
            completed.get("completed_stages") != list(range(43)) or
            not completed.get("guest_installed_matches_host_fixture")):
        raise RuntimeError("43-stage guest installation evidence is incomplete")
    source = SOURCE.read_bytes()
    hook_data = (HOOK / "GCFIXC.data.bin").read_bytes()
    if sha(source) != SOURCE_SHA256 or sha(hook_data) != HOOK_DATA_SHA256:
        raise RuntimeError("pinned source or combined hook differs")
    installed = (installer_output / "working.flash").read_bytes()
    current_hook = active(installed, "GCFIXC")
    if (current_hook.length != len(hook_data) or
            installed[16 + current_hook.data:16 + current_hook.data + len(hook_data)] != hook_data or
            marker(installed)[1] != ord("1") or
            installed[SIGNED] != source[SIGNED] or
            not original_active_records(source) <= active_hashes(installed)):
        raise RuntimeError("guest-installed input lacks the pinned active hook or users")
    output = Path(tempfile.mkdtemp(prefix="combined-hook-reset-gc-", dir=ROOT / ".build"))
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    flash = output / "working.flash"
    shutil.copyfile(installer_output / "working.flash", flash)
    package = output / "package"
    carrier = build_carrier(package, hook_data=hook_data)
    at, _ = marker(installed)
    armed = bytearray(installed)
    armed[16 + at] = ord("0")
    flash.write_bytes(armed)
    for name in ("EVCKPB", "EVCOMP"):
        script = package / f"{name}.py"
        run(output / f"send-{name}.txt", str(sender), str(bundle), str(flash),
            str(script), name, str(output / f"sent-{name}.state"), "--archive")
    sent = flash.read_bytes()
    if (active(sent, "EVCOMP").length != carrier["carrier_archive_length"] or
            marker(sent)[1] != ord("0") or sent[SIGNED] != source[SIGNED] or
            not original_active_records(source) <= active_hashes(sent)):
        raise RuntimeError("guest carrier transfer changed source records or marker")
    gd = active(source, "GCFIXD")
    gd_data = source[16 + gd.data:16 + gd.header]
    if sha(gd_data) != STAGE_SOURCE_SHA256 or sha(gd_data[:256]) != STAGE_FIRST_SHA256:
        raise RuntimeError("pinned GD00 bytes differ")
    target = free_header(sent) - len(gd_data)
    if sent[16 + target:16 + target + len(gd_data) + 44] != b"\xff" * (len(gd_data) + 44):
        raise RuntimeError("automatic GD00 target is occupied")
    screens = reset_and_auto_open(output, "auto-gd00", cli, bundle, flash)
    after = flash.read_bytes()
    changed = {index for index in range(PERSISTENT.start, PERSISTENT.stop)
               if sent[index] != after[index]}
    allowed = set(range(16 + target, 16 + target + 256)) | {16 + at}
    if (not changed or not changed <= allowed or
            after[16 + target:16 + target + 256] != gd_data[:256] or
            marker(after)[1] != ord(" ") or after[SIGNED] != source[SIGNED] or
            not original_active_records(source) <= active_hashes(after)):
        raise RuntimeError("Reset RAM GD00 resume wrote outside stage/marker or lost users")
    baseline = active_hashes(after)
    home, home_screen = guest_run(output, "after-auto-cold", cli, bundle, flash)
    assert_home(cli, bundle, flash, home)
    if flash.read_bytes()[PERSISTENT] != after[PERSISTENT]:
        raise RuntimeError("post-auto cold boot changed persistent flash")
    selected, selected_screen = guest_run(
        output, "after-auto-selected", cli, bundle, flash, home,
        keys="down down down down wait=300", cycles=400000000)
    _, idle_screen = guest_run(
        output, "after-auto-idle", cli, bundle, flash, selected,
        keys="up wait=300", cycles=400000000)
    selected_icon, idle_icon = icon_crop(selected_screen), icon_crop(idle_screen)
    if selected_icon == idle_icon:
        raise RuntimeError("post-auto selected and idle icons are identical")
    gc_menu, menu_screen = guest_run(
        output, "after-auto-gc-menu", cli, bundle, flash, home,
        keys="2nd 0 " + "down " * 94 + "enter enter wait=300", cycles=2400000000)
    if sha(menu_screen.read_bytes()) != GC_MENU_SHA256:
        raise RuntimeError("post-auto GarbageCollect menu differs")
    _, done_screen = guest_run(
        output, "after-auto-gc-done", cli, bundle, flash, gc_menu,
        keys="down enter wait=1000", cycles=1000000000)
    compacted = flash.read_bytes()
    if (sha(done_screen.read_bytes()) != GC_DONE_SHA256 or
            active_hashes(compacted) != baseline or compacted[SIGNED] != source[SIGNED]):
        raise RuntimeError("post-auto GarbageCollect changed active or signed records")
    cold, cold_screen = guest_run(output, "after-auto-post-gc-cold", cli, bundle, flash)
    assert_home(cli, bundle, flash, cold)
    new_selected, selected_screen_after = guest_run(
        output, "after-auto-post-gc-selected", cli, bundle, flash, cold,
        keys="down down down down wait=300", cycles=400000000)
    _, idle_screen_after = guest_run(
        output, "after-auto-post-gc-idle", cli, bundle, flash, new_selected,
        keys="up wait=300", cycles=400000000)
    if (icon_crop(selected_screen_after) != selected_icon or
            icon_crop(idle_screen_after) != idle_icon or
            active_hashes(flash.read_bytes()) != baseline):
        raise RuntimeError("post-GC icon states or Archive differ")
    _, apps_screen = guest_run(
        output, "after-auto-post-gc-apps", cli, bundle, flash, cold,
        keys=APPS_KEYS, cycles=2200000000)
    if (sha(apps_screen.read_bytes()) != FIXED_APPS_LIST_SHA256 or
            active_hashes(flash.read_bytes()) != baseline):
        raise RuntimeError("post-GC Apps list or Archive differs")
    result = {"scope": "43-stage guest-installed hook; emulator only",
              "installer_output": str(installer_output), "output": str(output),
              "carrier_archive_length": carrier["carrier_archive_length"],
              "gd00_target": f"0x{target:08x}", "gd00_first_sha256": sha(gd_data[:256]),
              "auto_screens": screens, "auto_changed_persistent_bytes": len(changed),
              "auto_change_confined_to_gd00_and_marker": True,
              "auto_marker_consumed": True,
              "selected_icon_sha256": sha(selected_icon), "idle_icon_sha256": sha(idle_icon),
              "post_gc_icons_preserved": True, "post_gc_apps_sha256": sha(apps_screen.read_bytes()),
              "post_gc_active_archive_preserved": True, "signed_unchanged": True,
              "limit": "input 43-stage package predates per-record payload guards; emulator only"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installer_output", type=Path)
    print(json.dumps(main(parser.parse_args().installer_output), indent=2))
