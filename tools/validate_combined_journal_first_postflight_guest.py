"""Cold Home, icon, GarbageCollect and Apps checks after journal-first install."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build_combined_checkpoint_journal_v1 import build_record, read as read_journal
from probe_apps_menu_regression import KEYS as APPS_KEYS, FIXED_APPS_LIST_SHA256
from validate_combined_hook_install_guest import HOOK
from validate_combined_hook_postflight_guest import icon_crop
from validate_evop_home18_persistent_guest import assert_home, guest_run
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256
from validate_resident_stage_gc import active_hashes


SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def main(installed: Path) -> dict:
    summary = json.loads((installed / "summary.json").read_text())
    if not summary.get("all_stages_exact") or not summary.get("stable_two_pass_binding"):
        raise RuntimeError("journal-first installation did not complete")
    output = installed / "postflight"
    if output.exists():
        raise RuntimeError("postflight output exists; use the completed install once")
    output.mkdir()
    flash = output / "working.flash"
    shutil.copyfile(installed / "working.flash", flash)
    source = flash.read_bytes()
    baseline = active_hashes(source)
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    manifest = json.loads((installed / "stages/manifest.json").read_text())
    hook_data = (HOOK / "GCFIXC.data.bin").read_bytes()
    hook_header = (HOOK / "GCFIXC.header.bin").read_bytes()
    inner, inner_header = build_record(manifest, hook_data, hook_header)
    journal, = (item for item in entries(source) if item.name == "EVJOUR" and item.status == 255)
    journal_bytes = source[16 + journal.data:16 + journal.header + 44]
    if source[16 + journal.data + 36:16 + journal.data + 36 + 1024] != inner:
        raise RuntimeError("completed install journal differs")
    read_journal(inner, inner_header, manifest, hook_data, hook_header)
    home, _ = guest_run(output, "cold-home", cli, bundle, flash)
    assert_home(cli, bundle, flash, home)
    selected, selected_screen = guest_run(
        output, "selected", cli, bundle, flash, home,
        keys="down down down down wait=300", cycles=400000000)
    unselected, unselected_screen = guest_run(
        output, "unselected", cli, bundle, flash, selected,
        keys="up wait=300", cycles=400000000)
    _, idle_screen = guest_run(output, "idle", cli, bundle, flash, unselected,
                               keys="wait=3000", cycles=400000000)
    selected_icon, idle_icon = icon_crop(selected_screen), icon_crop(unselected_screen)
    if selected_icon == idle_icon or icon_crop(idle_screen) != idle_icon:
        raise RuntimeError("journal-first selected/idle icon did not settle")
    gc_menu, gc_menu_screen = guest_run(
        output, "gc-menu", cli, bundle, flash, home,
        keys="2nd 0 " + "down " * 94 + "enter enter wait=300", cycles=2400000000)
    if sha(gc_menu_screen.read_bytes()) != GC_MENU_SHA256:
        raise RuntimeError("journal-first GarbageCollect menu differs")
    _, gc_done_screen = guest_run(
        output, "gc-done", cli, bundle, flash, gc_menu,
        keys="down enter wait=1000", cycles=1000000000)
    compacted = flash.read_bytes()
    moved, = (item for item in entries(compacted)
              if item.name == "EVJOUR" and item.status == 255)
    if (sha(gc_done_screen.read_bytes()) != GC_DONE_SHA256 or
            active_hashes(compacted) != baseline or compacted[SIGNED] != source[SIGNED] or
            moved.header == journal.header or
            compacted[16 + moved.data:16 + moved.header + 44] != journal_bytes):
        raise RuntimeError("journal-first GC changed active records or journal")
    cold, _ = guest_run(output, "post-gc-cold", cli, bundle, flash)
    assert_home(cli, bundle, flash, cold)
    _, post_screen = guest_run(output, "post-gc-selected", cli, bundle, flash, cold,
                               keys="down down down down wait=300", cycles=400000000)
    if icon_crop(post_screen) != selected_icon:
        raise RuntimeError("journal-first icon changed after GC")
    _, apps_screen = guest_run(output, "post-gc-apps", cli, bundle, flash, cold,
                               keys=APPS_KEYS, cycles=2200000000)
    if (sha(apps_screen.read_bytes()) != FIXED_APPS_LIST_SHA256 or
            active_hashes(flash.read_bytes()) != baseline):
        raise RuntimeError("journal-first Apps list or Archive differs")
    result = {"scope": "journal-first guest install postflight; emulator only",
              "installed_output": str(installed), "journal_relocated": moved.header != journal.header,
              "journal_exact_after_gc": True, "active_archive_preserved": True,
              "signed_unchanged": True, "selected_idle_distinct": True,
              "idle_stable": True, "selected_icon_sha256": sha(selected_icon),
              "idle_icon_sha256": sha(idle_icon),
              "post_gc_icons_preserved": True, "post_gc_home_asserted": True,
              "post_gc_apps_sha256": sha(apps_screen.read_bytes())}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installed", type=Path)
    print(json.dumps(main(parser.parse_args().installed), indent=2))
