"""Exercise Reset RAM, icon states, GC, and Apps with fallback E beside new C.

The completed installation is copied to a new disposable flash. This script
never contacts the physical calculator or edits the original trial image.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build_combined_checkpoint_journal import action, read as read_journal
from probe_apps_menu_regression import KEYS as APPS_KEYS, FIXED_APPS_LIST_SHA256
from validate_archive_wrap import run
from validate_combined_hook_install_guest import HOOK
from validate_combined_hook_postflight_guest import icon_crop
from validate_combined_journal_two_stage_resume_guest import inner, model_header
from validate_evop_home18_persistent_guest import assert_home, guest_run
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256
from validate_resident_stage_gc import active_hashes


SIGNED = slice(16 + 0x380000, 16 + 0x680000)
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)
PLAN = ROOT / ".build/fallback-combined-v2-plan-2idhyswl"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def reset_ram(output: Path, cli: Path, bundle: Path, flash: Path,
              home: Path, phase: str) -> Path:
    steps = (("memory", home, "wait=2500 2nd toggle wait=500", 850000000, 0),
             ("reset-menu", None, "7 wait=500", 300000000, 0),
             ("confirm", None, "1 wait=500", 300000000, 0),
             ("cleared", None, "2 wait=1000", 600000000, 1),
             ("home", None, "enter wait=300", 300000000, 1))
    prior = home
    for label, _, keys, cycles, resets in steps:
        prior, _ = guest_run(output, f"{phase}-reset-{label}", cli, bundle, flash,
                             prior, keys=keys, cycles=cycles, resets=resets)
    assert_home(cli, bundle, flash, prior)
    return prior


def main(installed: Path) -> dict:
    summary = json.loads((installed / "summary.json").read_text("utf-8"))
    if not (summary.get("stages_0_to_41_guest_run_once_across_lineage") and
            summary.get("slots_0_to_41_guest_committed_across_lineage") and
            summary.get("terminal_word0_word1_magic_guest_written")):
        raise RuntimeError("fallback-v2 guest install lineage is incomplete")
    output = Path(tempfile.mkdtemp(prefix="fallback-postflight-v2-", dir=installed))
    print("OUTPUT", output, flush=True)
    flash = output / "working.flash"
    shutil.copyfile(installed / "working.flash", flash)
    source = flash.read_bytes()
    baseline = active_hashes(source)
    plan_dir = Path(summary.get("host_plan", str(PLAN)))
    manifest = json.loads((plan_dir / "stages/manifest.json").read_text("utf-8"))
    hook_dir = plan_dir if (plan_dir / "GCFIXC.data.bin").is_file() else HOOK
    data = (hook_dir / "GCFIXC.data.bin").read_bytes()
    header = (hook_dir / "GCFIXC.header.bin").read_bytes()
    journal, = (item for item in entries(source)
                if item.name == "EVJOUR" and item.status == 255)
    record = source[16 + journal.data:16 + journal.header + 44]
    journal_head = source[16 + journal.header:16 + journal.header + 44]
    active_c = [item for item in entries(source)
                if item.name == "GCFIXC" and item.status == 255]
    active_e = [item for item in entries(source)
                if item.name == "GCFIXE" and item.status == 255]
    if len(active_c) != 1 or len(active_e) != 1:
        raise RuntimeError("activated C and fallback E must both remain active")
    progress, state = action(inner(source, journal.data), model_header(journal_head),
                             manifest, data, header, source)
    if (progress.completed, progress.pending, state) != (43, "done", "done"):
        raise RuntimeError("installed v2 journal is incomplete")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    home, _ = guest_run(output, "initial-home", cli, bundle, flash)
    assert_home(cli, bundle, flash, home)
    reset_home = reset_ram(output, cli, bundle, flash, home, "pre-gc")
    if flash.read_bytes()[PERSISTENT] != source[PERSISTENT]:
        raise RuntimeError("Reset RAM changed persistent flash")
    reset_home, _ = guest_run(output, "after-reset-cold", cli, bundle, flash)
    assert_home(cli, bundle, flash, reset_home)
    selected, selected_screen = guest_run(output, "selected", cli, bundle,
        flash, reset_home, keys="down down down down wait=300", cycles=400000000)
    idle, idle_screen = guest_run(output, "idle", cli, bundle, flash,
        selected, keys="up wait=300", cycles=400000000)
    _, stable_screen = guest_run(output, "stable-idle", cli, bundle, flash,
        idle, keys="wait=3000", cycles=400000000)
    selected_icon, idle_icon = icon_crop(selected_screen), icon_crop(idle_screen)
    if selected_icon == idle_icon or idle_icon != icon_crop(stable_screen):
        raise RuntimeError("selected and idle icons do not differ or settle")
    _, apps_before = guest_run(output, "pre-gc-apps", cli, bundle, flash,
        reset_home, keys=APPS_KEYS, cycles=2200000000)
    if sha(apps_before.read_bytes()) != FIXED_APPS_LIST_SHA256:
        raise RuntimeError("pre-GC Apps list differs")
    gc_menu, gc_menu_screen = guest_run(output, "gc-menu", cli, bundle, flash,
        reset_home, keys="2nd 0 " + "down " * 94 + "enter enter wait=300",
        cycles=2400000000)
    if sha(gc_menu_screen.read_bytes()) != GC_MENU_SHA256:
        raise RuntimeError("GarbageCollect menu differs")
    _, gc_done_screen = guest_run(output, "gc-done", cli, bundle, flash,
        gc_menu, keys="down enter wait=1000", cycles=1000000000)
    compacted = flash.read_bytes()
    moved, = (item for item in entries(compacted)
              if item.name == "EVJOUR" and item.status == 255)
    if (len([item for item in entries(compacted)
             if item.name == "GCFIXC" and item.status == 255]) != 1 or
            len([item for item in entries(compacted)
                 if item.name == "GCFIXE" and item.status == 255]) != 1):
        raise RuntimeError("GC removed active C or fallback E")
    if (sha(gc_done_screen.read_bytes()) != GC_DONE_SHA256 or
            active_hashes(compacted) != baseline or
            compacted[SIGNED] != source[SIGNED] or moved.header == journal.header or
            compacted[16 + moved.data:16 + moved.header + 44] != record):
        raise RuntimeError("GC changed active records, journal, or signed image")
    moved_head = compacted[16 + moved.header:16 + moved.header + 44]
    # The journal's binding survives relocation, but the original stage VMAs
    # are historical after compaction. Validate its token chain with read().
    progress = read_journal(inner(compacted, moved.data), model_header(moved_head),
                            manifest, data, header)
    if (progress.completed, progress.pending) != (42, "terminal-intent"):
        raise RuntimeError("relocated journal token chain no longer decodes")
    cold, _ = guest_run(output, "post-gc-cold", cli, bundle, flash)
    assert_home(cli, bundle, flash, cold)
    post_selected_state, post_selected = guest_run(output, "post-gc-selected", cli, bundle,
        flash, cold, keys="down down down down wait=300", cycles=400000000)
    if icon_crop(post_selected) != selected_icon:
        raise RuntimeError("selected icon changed after GC")
    post_idle_state, post_idle = guest_run(output, "post-gc-idle", cli, bundle,
        flash, post_selected_state, keys="up wait=300", cycles=400000000)
    _, post_stable_idle = guest_run(output, "post-gc-stable-idle", cli, bundle,
        flash, post_idle_state, keys="wait=3000", cycles=400000000)
    if icon_crop(post_idle) != idle_icon or icon_crop(post_stable_idle) != idle_icon:
        raise RuntimeError("idle icon changed or flickered after GC")
    _, apps_after = guest_run(output, "post-gc-apps", cli, bundle, flash,
        cold, keys=APPS_KEYS, cycles=2200000000)
    if (sha(apps_after.read_bytes()) != FIXED_APPS_LIST_SHA256 or
            active_hashes(flash.read_bytes()) != baseline):
        raise RuntimeError("post-GC Apps list or Archive differs")
    post_reset_home = reset_ram(output, cli, bundle, flash, cold, "post-gc")
    if (active_hashes(flash.read_bytes()) != baseline or
            flash.read_bytes()[PERSISTENT] != compacted[PERSISTENT] or
            flash.read_bytes()[SIGNED] != source[SIGNED]):
        raise RuntimeError("post-GC Reset RAM changed persistent or signed flash")
    result = {"scope": "fallback E and replacement C v2 postflight; emulator only",
              "installed_output": str(installed), "reset_ram_before_gc": True,
              "c_and_e_active_before_and_after_gc": True,
              "c_selected_for_18_tile_home": True,
              "selected_idle_distinct_and_stable": True,
              "apps_list_before_gc": True, "garbage_collect_completed": True,
              "journal_relocated_byte_identical": True,
              "journal_decodes_after_gc": True, "post_gc_cold_home": True,
              "post_gc_selected_icon_preserved": True,
              "post_gc_idle_icon_preserved_and_stable": True,
              "post_gc_apps_list": True, "reset_ram_after_gc": bool(post_reset_home),
              "active_archive_preserved": True, "signed_unchanged": True,
              "selected_icon_sha256": sha(selected_icon),
              "idle_icon_sha256": sha(idle_icon)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installed", type=Path)
    print(json.dumps(main(parser.parse_args().installed), indent=2))
