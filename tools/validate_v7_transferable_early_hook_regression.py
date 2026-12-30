"""Check GC, icon focus, cold boot and Reset RAM on the early-hook guest image."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from probe_apps_menu_regression import FIXED_APPS_LIST_SHA256, KEYS as APPS_KEYS
from validate_archive_wrap import HOME_SHA256, run
from validate_resident_gated_order import reset_ram
from validate_resident_stage_gc import active_hashes
from validate_v7_rebased_early_hook_reset import digest


SOURCE = ROOT / ".build/guest-resident-upgrade-822mog59/working.flash"
SOURCE_SHA = "02aa25420125a02a08f27f2cb6543197058b76c94b1ad008cb71b7b348f35171"
SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def main() -> None:
    original = SOURCE.read_bytes()
    if digest(original) != SOURCE_SHA:
        raise RuntimeError("pinned guest-installed early hook changed")
    hooks = [item for item in entries(original)
             if item.name == "GCFIXD" and item.status == 255 and item.length == 12288]
    if len(entries(original)) != 15 or len(hooks) != 1:
        raise RuntimeError("source lacks the active early hook")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-transferable-early-regression-", dir=ROOT / ".build"))
    gc_result = json.loads(run(
        output / "gc-validator.txt", "python",
        str(ROOT / "tools/validate_resident_gc_final_gc.py"),
        "--source", str(SOURCE), "--expected-hook", "GCFIXD"))
    gc_dir = Path(gc_result["output"])
    flash = gc_dir / "working.flash"
    compacted = flash.read_bytes()
    if (not gc_result["gc_preserved_active_records"] or
            not gc_result["apps_list_before_and_after_gc"] or
            not gc_result["cold_home_before_and_after_gc"] or
            compacted[SIGNED] != original[SIGNED] or
            active_hashes(compacted) != active_hashes(original)):
        raise RuntimeError("GC changed signed images, active records, Home or Apps list")
    focus = json.loads(run(output / "focus-validator.txt", "python",
                           str(ROOT / "tools/validate_gc_hover_icon.py"), str(flash)))
    if (focus["selected_rgb"] != [0, 255, 255] or
            focus["idle_rgb"] != [0, 105, 214] or
            focus["changed_icon_pixels"] != 1080 or
            not focus["archive_unchanged"]):
        raise RuntimeError("post-GC selected/idle icon control changed")
    after_reset, home_state = reset_ram(output, "post-gc", flash,
                                        gc_dir / "post.state", bundle, cli)
    if (after_reset[SIGNED] != original[SIGNED] or
            active_hashes(after_reset) != active_hashes(original)):
        raise RuntimeError("post-GC Reset RAM changed active Archive or signed images")
    cold_state, cold_screen = output / "cold-after-reset.state", output / "cold-after-reset.png"
    cold_report = run(output / "cold-after-reset.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--keys", "wait=300",
                      "--max-cycles", "700000000", "--save-state", str(cold_state),
                      "--screenshot", str(cold_screen))
    if "resets: 0 " not in cold_report or digest(cold_screen.read_bytes()) != HOME_SHA256:
        raise RuntimeError("cold boot after GC and Reset RAM did not reach Home")
    apps_screen = output / "apps-after-reset.png"
    apps_report = run(output / "apps-after-reset.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(cold_state),
                      "--keys", APPS_KEYS, "--max-cycles", "2200000000",
                      "--screenshot", str(apps_screen))
    if ("resets: 0 " not in apps_report or
            digest(apps_screen.read_bytes()) != FIXED_APPS_LIST_SHA256 or
            active_hashes(flash.read_bytes()) != active_hashes(original)):
        raise RuntimeError("Apps list after Reset RAM changed")
    after_focus = json.loads(run(output / "focus-after-reset.txt", "python",
                                 str(ROOT / "tools/validate_gc_hover_icon.py"), str(flash)))
    if (after_focus["changed_icon_pixels"] != 1080 or
            after_focus["selected_rgb"] != focus["selected_rgb"] or
            after_focus["idle_rgb"] != focus["idle_rgb"] or
            active_hashes(flash.read_bytes()) != active_hashes(original)):
        raise RuntimeError("icon focus or Archive changed after Reset RAM")
    if any(item.name == "GCFIXC" and item.status == 255
           for item in entries(flash.read_bytes())):
        raise RuntimeError("unexpected final GCFIXC runner was installed")
    summary = {"source_sha256": SOURCE_SHA,
               "active_record_count": sum(active_hashes(original).values()),
               "gc_evidence_dir": str(gc_dir),
               "focus_evidence_dir": focus["evidence_dir"],
               "focus_after_reset_evidence_dir": after_focus["evidence_dir"],
               "gc_and_apps_list_passed": True,
               "selected_idle_pixels_changed": 1080,
               "cold_boot_and_reset_ram_passed": True,
               "signed_and_active_archive_preserved": True,
               "final_GCFIXC_runner_installed": False,
               "scope": "guest-installed emulator early hook only; final runner functionality unverified",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
