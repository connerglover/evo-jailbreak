"""Observe Apps-list Delete on a disposable unsigned-App emulator image."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from PIL import Image

from audit_launcher_registry import ROOT, audit
from archive_checkpoint_scan import entries
from probe_apps_menu_regression import FIXED_APPS_LIST_SHA256, KEYS
from validate_archive_wrap import run


SOURCE = ROOT / ".build/resident-gc-final-gc-05j3dxzy/working.flash"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE,
                        help="disposable emulator flash with the repaired Apps list")
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="app-list-delete-", dir=ROOT / ".build"))
    results = {}
    for name, steps in (("EvoColor", 2), ("SmartPad", 6)):
        flash = output / f"{name}.flash"
        shutil.copyfile(args.source.resolve(), flash)
        original = flash.read_bytes()
        list_state = output / f"{name}-list.state"
        list_screen = output / f"{name}-list.png"
        list_report = run(output / f"{name}-list.txt", str(cli), "run", str(bundle),
                          "--flash-file", str(flash), "--keys", KEYS,
                          "--max-cycles", "2200000000", "--save-state",
                          str(list_state), "--screenshot", str(list_screen))
        if ("resets: 0 " not in list_report or
                digest(list_screen) != FIXED_APPS_LIST_SHA256):
            raise RuntimeError(f"{name}: Apps list did not open on the source fixture")
        action_screen = output / f"{name}-delete.png"
        prompt_state = output / f"{name}-delete.state"
        action_report = run(output / f"{name}-delete.txt", str(cli), "run",
                            str(bundle), "--flash-file", str(flash),
                            "--load-state", str(list_state),
                            "--keys", "down " * steps + "del wait=500",
                            "--max-cycles", "900000000", "--save-state",
                            str(prompt_state), "--screenshot", str(action_screen))
        current = flash.read_bytes()
        results[name] = {
            "prompt_no_reset": "resets: 0 " in action_report,
            "screen": str(action_screen),
            "screen_sha256": digest(action_screen),
            "archive_unchanged": current[16 + 0x680000:16 + 0x1000000] ==
                                 original[16 + 0x680000:16 + 0x1000000],
            "signed_images_unchanged": current[16 + 0x380000:16 + 0x680000] ==
                                       original[16 + 0x380000:16 + 0x680000],
        }
        if name == "EvoColor":
            confirmed_screen = output / "EvoColor-confirmed.png"
            confirm_report = run(output / "EvoColor-confirmed.txt", str(cli),
                                 "run", str(bundle), "--flash-file", str(flash),
                                 "--load-state", str(prompt_state),
                                 "--keys", "down enter wait=500",
                                 "--max-cycles", "900000000", "--screenshot",
                                 str(confirmed_screen))
            after_confirm = flash.read_bytes()
            changed = [at for at in range(0x680000, 0x1000000)
                       if after_confirm[16 + at] != original[16 + at]]
            evo_records = [(e.name, e.status, e.length) for e in entries(after_confirm)
                           if e.name in ("EvoColor", "GCFIXC", "GCFIXD", "GCBOOT")]
            cold_screen = output / "EvoColor-cold.png"
            cold_report = run(output / "EvoColor-cold.txt", str(cli), "run",
                              str(bundle), "--flash-file", str(flash),
                              "--keys", "wait=2500 down down down down wait=300",
                              "--max-cycles", "2200000000",
                              "--screenshot", str(cold_screen))
            if ("resets: 0 " not in confirm_report or changed or
                    after_confirm[16 + 0x380000:16 + 0x680000] !=
                    original[16 + 0x380000:16 + 0x680000] or
                    "resets: 0 " not in cold_report or
                    Image.open(cold_screen).convert("RGB").getpixel((55, 180)) !=
                    (0, 255, 255)):
                raise RuntimeError("EvoColor Delete changed flash or failed cold re-registration")
            results[name]["confirmed"] = {
                "guest_no_reset": "resets: 0 " in confirm_report,
                "screen": str(confirmed_screen),
                "archive_changed_bytes": len(changed),
                "archive_changed_offsets": [f"0x{at:08x}" for at in changed[:32]],
                "signed_images_unchanged": after_confirm[16 + 0x380000:16 + 0x680000] ==
                                           original[16 + 0x380000:16 + 0x680000],
                "relevant_records": evo_records,
                "cold_no_reset": "resets: 0 " in cold_report,
                "cold_screen": str(cold_screen),
                "cold_evo_tile_visible": True,
            }
    summary = {"cases": results, "scope": "disposable emulator; no calculator access",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
