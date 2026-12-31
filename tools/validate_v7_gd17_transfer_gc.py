"""Check GC and Reset RAM on a completed corrected-content guest fixture."""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from probe_apps_menu_regression import FIXED_APPS_LIST_SHA256, KEYS as APPS_KEYS
from run_v7_gd17_transfer_guest import SIGNED, digest
from validate_archive_wrap import HOME_SHA256, run
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256
from validate_resident_gated_order import reset_ram
from validate_resident_stage_gc import active_hashes


def users(image: bytes) -> Counter[str]:
    """All active raw records, including types whose name parser is blank."""
    return Counter(digest(image[16 + e.data:16 + e.header + 44])
                   for e in entries(image) if e.status == 255)


def has_users(image: bytes, expected: Counter[str]) -> bool:
    return expected <= users(image)


def main() -> dict:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-flash", type=Path, required=True)
    parser.add_argument("--final-flash", type=Path, required=True)
    args = parser.parse_args()
    source = args.source_flash.read_bytes()
    final = args.final_flash.read_bytes()
    saved = Counter(digest(source[16 + e.data:16 + e.header + 44])
                    for e in entries(source) if e.status == 255 and e.name != "GCFIXB")
    if sum(saved.values()) != 13 or len([e for e in entries(final)
                                 if e.name == "GCFIXC" and e.status == 255]) != 1:
        raise RuntimeError("source users or final GCFIXC record missing")
    if not has_users(final, saved) or final[SIGNED] != source[SIGNED]:
        raise RuntimeError("final source changed saved user or signed bytes")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-gd17-transfer-gc-", dir=ROOT / ".build"))
    flash = output / "lifecycle.flash"
    flash.write_bytes(final)
    state, screen = output / "pre-gc.state", output / "pre-gc.png"
    report = run(output / "pre-gc.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--keys", "wait=300",
                 "--max-cycles", "700000000", "--save-state", str(state),
                 "--screenshot", str(screen))
    if "resets: 0 " not in report or digest(screen.read_bytes()) != HOME_SHA256:
        raise RuntimeError("pre-GC Home failed")
    apps = output / "apps-before.png"
    report = run(output / "apps-before.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(state),
                 "--keys", APPS_KEYS, "--max-cycles", "2200000000",
                 "--screenshot", str(apps))
    if "resets: 0 " not in report or digest(apps.read_bytes()) != FIXED_APPS_LIST_SHA256:
        raise RuntimeError("pre-GC Apps list failed")
    active = active_hashes(flash.read_bytes())
    menu_state, menu = output / "gc-menu.state", output / "gc-menu.png"
    report = run(output / "gc-menu.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(state),
                 "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
                 "--max-cycles", "2400000000", "--save-state", str(menu_state),
                 "--screenshot", str(menu))
    if "resets: 0 " not in report or digest(menu.read_bytes()) != GC_MENU_SHA256:
        raise RuntimeError("GC menu failed")
    done = output / "gc-done.png"
    report = run(output / "gc-done.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(menu_state),
                 "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
                 "--screenshot", str(done))
    compacted = flash.read_bytes()
    if ("resets: 0 " not in report or digest(done.read_bytes()) != GC_DONE_SHA256 or
            active_hashes(compacted) != active or compacted[SIGNED] != source[SIGNED] or
            not has_users(compacted, saved)):
        raise RuntimeError("GC lost active app, saved users, or signed bytes")
    post_state, post_home = output / "post-home.state", output / "post-home.png"
    report = run(output / "post-home.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--keys", "wait=300",
                 "--max-cycles", "700000000", "--save-state", str(post_state),
                 "--screenshot", str(post_home))
    if "resets: 0 " not in report or digest(post_home.read_bytes()) != HOME_SHA256:
        raise RuntimeError("post-GC cold Home failed")
    apps_after = output / "apps-after.png"
    report = run(output / "apps-after.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(post_state),
                 "--keys", APPS_KEYS, "--max-cycles", "2200000000",
                 "--screenshot", str(apps_after))
    if "resets: 0 " not in report or digest(apps_after.read_bytes()) != FIXED_APPS_LIST_SHA256:
        raise RuntimeError("post-GC Apps list failed")
    reset, _ = reset_ram(output, "post-gc", flash, post_state, bundle, cli)
    if (active_hashes(reset) != active or reset[SIGNED] != source[SIGNED] or
            not has_users(reset, saved)):
        raise RuntimeError("post-GC Reset RAM lost active app or protected bytes")
    result = {"physical_dispatch_enabled": False,
              "source_guest_sha256": digest(source),
              "final_pre_gc_sha256": digest(final),
              "cold_home_pre_and_post_gc": True,
              "apps_list_pre_and_post_gc": True,
              "gc_active_records_preserved": True,
              "post_gc_reset_ram_preserved": True,
              "thirteen_guest_user_records_and_signed_bytes_preserved": True,
              "scope": "disposable corrected-content guest; no physical GC test",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    main()
