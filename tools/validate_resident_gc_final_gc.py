"""Check the completed strict GCFIXC fixture through cold boot and GC."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from probe_apps_menu_regression import FIXED_APPS_LIST_SHA256, KEYS as APPS_KEYS
from validate_archive_wrap import HOME_SHA256, run
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256
from validate_resident_stage_gc import active_hashes

SOURCE = ROOT / ".build/all-stage-after_gc-tfflmqek/working.flash"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--expected-hook", choices=("GCFIXB", "GCFIXC", "GCFIXD"),
                        default="GCFIXC")
    parser.add_argument("--expected-length", type=int)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="resident-gc-final-gc-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    flash.write_bytes(args.source.read_bytes())
    before = flash.read_bytes()
    original_hashes = active_hashes(before)
    active_hook = [e for e in entries(before)
                   if e.name == args.expected_hook and e.status == 255]
    expected_length = (args.expected_length if args.expected_length is not None
                       else 12288 if args.expected_hook in ("GCFIXB", "GCFIXD") else 6144)
    if len(active_hook) != 1 or active_hook[0].length != expected_length:
        raise RuntimeError(f"source lacks unique active {args.expected_hook}")

    home_state = output / "home.state"
    home_screen = output / "home.png"
    home_report = run(output / "home.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--keys", "wait=300",
                      "--max-cycles", "700000000", "--save-state", str(home_state),
                      "--screenshot", str(home_screen))
    if "resets: 0 " not in home_report or digest(home_screen) != HOME_SHA256:
        raise RuntimeError("completed record did not cold boot to Home")

    apps_screen = output / "apps-before.png"
    apps_report = run(output / "apps-before.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(home_state),
                      "--keys", APPS_KEYS, "--max-cycles", "2200000000",
                      "--screenshot", str(apps_screen))
    if ("resets: 0 " not in apps_report or
            digest(apps_screen) != FIXED_APPS_LIST_SHA256 or
            flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
            before[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("Apps list failed before GC")

    menu_state = output / "menu.state"
    menu_screen = output / "menu.png"
    menu_report = run(output / "menu.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(home_state),
                      "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
                      "--max-cycles", "2400000000", "--save-state", str(menu_state),
                      "--screenshot", str(menu_screen))
    if "resets: 0 " not in menu_report or digest(menu_screen) != GC_MENU_SHA256:
        raise RuntimeError("GC menu did not open")
    done_screen = output / "done.png"
    done_report = run(output / "done.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(menu_state),
                      "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
                      "--screenshot", str(done_screen))
    compacted = flash.read_bytes()
    if ("resets: 0 " not in done_report or digest(done_screen) != GC_DONE_SHA256 or
            active_hashes(compacted) != original_hashes or
            compacted[16 + 0x380000:16 + 0x680000] !=
            before[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("GC failed or changed active records or signed images")

    post_state = output / "post.state"
    post_screen = output / "post.png"
    post_report = run(output / "post.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--keys", "wait=300",
                      "--max-cycles", "700000000", "--save-state", str(post_state),
                      "--screenshot", str(post_screen))
    if "resets: 0 " not in post_report or digest(post_screen) != HOME_SHA256:
        raise RuntimeError("compacted record did not cold boot to Home")
    post_apps = output / "apps-after.png"
    post_apps_report = run(output / "apps-after.txt", str(cli), "run", str(bundle),
                           "--flash-file", str(flash), "--load-state", str(post_state),
                           "--keys", APPS_KEYS, "--max-cycles", "2200000000",
                           "--screenshot", str(post_apps))
    if ("resets: 0 " not in post_apps_report or
            digest(post_apps) != FIXED_APPS_LIST_SHA256 or
            active_hashes(flash.read_bytes()) != original_hashes):
        raise RuntimeError("Apps list failed after GC")
    result = {"output": str(output), "active_records": sum(original_hashes.values()),
              "expected_hook": args.expected_hook,
              "expected_length": expected_length,
              "gc_preserved_active_records": True, "signed_images_unchanged": True,
              "cold_home_before_and_after_gc": True,
              "apps_list_before_and_after_gc": True,
              "scope": "disposable emulator only"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
