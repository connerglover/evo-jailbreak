"""Cold boot, icon, and GarbageCollect checks for a guest-installed GCFIXC.

Accepts the output directory from validate_combined_hook_install_guest.py.
Only its disposable working.flash is modified; no physical USB port is used.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import tempfile

from PIL import Image

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build_v7_auto_evop_hook_guest import SOURCE
from probe_apps_menu_regression import KEYS as APPS_KEYS, FIXED_APPS_LIST_SHA256
from validate_archive_wrap import KEYS as PYTHON_KEYS, run
from validate_evop_home18_persistent_guest import guest_run
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256
from validate_layout_app_installer import INSTALL_SHA256, screenshot_matches
from validate_resident_stage_gc import active_hashes


SIGNED = slice(16 + 0x380000, 16 + 0x680000)
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)
COLD_HOME_SHA256 = "c35db1a28f0b956201620b3dff56f8c14ec9745cf35b08df2ae746f6f263cdfa"
POST_GC_HOME_SHA256 = "113d2b3019be90b213f201f8217127b5fa7e5ecf44f2cb03c03e9a3289f6d6fe"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def icon_crop(path: Path) -> bytes:
    image = Image.open(path).convert("RGB")
    return image.crop((23, 167, 87, 231)).tobytes()


def main(output: Path) -> dict:
    summary = json.loads((output / "summary.json").read_text())
    if not summary["guest_installed_matches_host_fixture"]:
        raise RuntimeError("guest installation did not complete")
    flash = output / "working.flash"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    source = SOURCE.read_bytes()
    manifest = json.loads((output / "stages/manifest.json").read_text())
    first = manifest["stages"][0]
    if first["label"] != "data" or first["index"] != 0:
        raise RuntimeError("first guarded data stage differs")
    # A fresh interruption trial on each invocation prevents cached evidence
    # from being mistaken for a newly executed stage.
    interruption = Path(tempfile.mkdtemp(prefix="interrupted-first-", dir=output))
    interrupted = interruption / "working.flash"
    prefix = bytearray(source)
    target = int(first["target_vma"], 16)
    installed_data = flash.read_bytes()[16 + target:16 + target + 16]
    prefix[16 + target:16 + target + 16] = installed_data
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    sent_state = interruption / "sent.state"
    if sha(Path(first["program"]).read_bytes()) != first["program_sha256"]:
        raise RuntimeError("first-stage executable differs from manifest")
    interrupted.write_bytes(prefix)
    run(interruption / "send.txt", str(sender), str(bundle),
        str(interrupted), first["program"], "INSTALL", str(sent_state))
    resumed_screen = interruption / "resumed.png"
    report_path = interruption / "resumed.txt"
    if interrupted.read_bytes()[PERSISTENT] != prefix[PERSISTENT]:
        raise RuntimeError("interrupted stage transfer changed persistent flash")
    resumed = run(report_path, str(cli), "run", str(bundle),
                  "--flash-file", str(interrupted), "--load-state", str(sent_state),
                  "--keys", PYTHON_KEYS, "--max-cycles", "650000000",
                  "--screenshot", str(resumed_screen))
    after_resume = interrupted.read_bytes()
    lo, hi = 16 + target, 16 + target + first["bytes"]
    if ("resets: 0 " not in resumed or
            not screenshot_matches(resumed_screen, INSTALL_SHA256) or
            after_resume[lo:hi] != flash.read_bytes()[lo:hi] or
            after_resume[PERSISTENT.start:lo] != prefix[PERSISTENT.start:lo] or
            after_resume[hi:PERSISTENT.stop] != prefix[hi:PERSISTENT.stop]):
        raise RuntimeError("interrupted first block did not resume within stage boundary")
    installed = flash.read_bytes()
    baseline = active_hashes(installed)
    if installed[SIGNED] != source[SIGNED]:
        raise RuntimeError("installed guest signed bytes differ")
    home, home_screen = guest_run(output, "installed-cold-home", cli, bundle, flash)
    if (sha(home_screen.read_bytes()) != COLD_HOME_SHA256 or
            flash.read_bytes()[PERSISTENT] != installed[PERSISTENT]):
        raise RuntimeError("installed hook cold boot changed flash or Home")
    selected, selected_screen = guest_run(
        output, "installed-icon-selected", cli, bundle, flash, home,
        keys="down down down down wait=300", cycles=400000000)
    unselected, unselected_screen = guest_run(
        output, "installed-icon-unselected", cli, bundle, flash, selected,
        keys="up wait=300", cycles=400000000)
    _, idle_screen = guest_run(
        output, "installed-icon-idle", cli, bundle, flash, unselected,
        keys="wait=3000", cycles=400000000)
    selected_icon = icon_crop(selected_screen)
    idle_icon = icon_crop(unselected_screen)
    if selected_icon == idle_icon or icon_crop(idle_screen) != idle_icon:
        raise RuntimeError("selected/idle EvoColor icon does not differ and settle")
    if flash.read_bytes()[PERSISTENT] != installed[PERSISTENT]:
        raise RuntimeError("icon navigation changed flash")
    gc_menu, gc_menu_screen = guest_run(
        output, "installed-gc-menu", cli, bundle, flash, home,
        keys="2nd 0 " + "down " * 94 + "enter enter wait=300", cycles=2400000000)
    if sha(gc_menu_screen.read_bytes()) != GC_MENU_SHA256:
        raise RuntimeError("GarbageCollect menu differs")
    _, gc_done_screen = guest_run(
        output, "installed-gc-done", cli, bundle, flash, gc_menu,
        keys="down enter wait=1000", cycles=1000000000)
    compacted = flash.read_bytes()
    if (sha(gc_done_screen.read_bytes()) != GC_DONE_SHA256 or
            active_hashes(compacted) != baseline or compacted[SIGNED] != source[SIGNED]):
        raise RuntimeError("GarbageCollect changed active Archive or signed bytes")
    cold, cold_screen = guest_run(output, "installed-post-gc-cold", cli, bundle, flash)
    if (sha(cold_screen.read_bytes()) != POST_GC_HOME_SHA256 or
            compacted[SIGNED] != flash.read_bytes()[SIGNED]):
        raise RuntimeError("post-GarbageCollect cold boot changed Home or signed bytes")
    _, after_screen = guest_run(
        output, "installed-post-gc-icon", cli, bundle, flash, cold,
        keys="down down down down wait=300", cycles=400000000)
    if (icon_crop(after_screen) != selected_icon or
            active_hashes(flash.read_bytes()) != baseline or
            len([item for item in entries(flash.read_bytes())
                 if item.name == "GCFIXC" and item.status == 255]) != 1):
        raise RuntimeError("post-GarbageCollect icon or active hook differs")
    _, apps_screen = guest_run(
        output, "installed-post-gc-apps", cli, bundle, flash, cold,
        keys=APPS_KEYS, cycles=2200000000)
    if (sha(apps_screen.read_bytes()) != FIXED_APPS_LIST_SHA256 or
            active_hashes(flash.read_bytes()) != baseline):
        raise RuntimeError("post-GarbageCollect Apps list or Archive differs")
    result = {"scope": "guest-installed combined GCFIXC postflight; emulator only",
              "installed_output": str(output), "cold_home_sha256": sha(home_screen.read_bytes()),
              "interrupted_first_block_resumed_within_stage": True,
              "interruption_trial": str(interruption),
              "first_stage_executable_sha256_verified": True,
              "interrupted_screen_sha256": sha(resumed_screen.read_bytes()),
              "selected_icon_sha256": sha(selected_icon),
              "idle_icon_sha256": sha(idle_icon),
              "selected_idle_distinct": True, "idle_stable": True,
              "gc_menu_sha256": sha(gc_menu_screen.read_bytes()),
              "gc_done_sha256": sha(gc_done_screen.read_bytes()),
              "active_archive_preserved": True, "signed_unchanged": True,
              "post_gc_cold_home": True, "post_gc_selected_icon_preserved": True}
    result["post_gc_apps_list_sha256"] = sha(apps_screen.read_bytes())
    (output / "postflight.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    print(json.dumps(main(parser.parse_args().output), indent=2))
