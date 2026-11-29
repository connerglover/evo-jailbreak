"""Compare 2nd-key actions with the Evo OS's own calculator editor."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from PIL import Image

from demo.flowce.validate_xip_archive_session import guest

# Reviewed screenshots from the stock calculator editor on OS 7.1.0.4421.
# The changing status bar is excluded from the hash.
MEANINGS = {
    "r3c4": ("scientific E", "dd34a11027fc2eee2f2b723a57730a3e8dc643cd0decddc422a5a5d38e8a293f"),
    "r3c6": ("Angle menu", "a15f44b4c9e73cd75de244043d7566005a1f26a4b4f47dbaa0601c26d8c15f2c"),
    "r5c6": ("Matrix menu", "75e5b3c379d680f1d54e283c2f7ee3f683027ba0bfb71a1f17b0f9b2d6b41d20"),
    "r6c1": ("Memory menu", "0c7df765de9dfd653af35f4258d4a3ab794e6177725d3272ec02fe5fa2a33bfb"),
    "r6c2": ("right bracket", "8c36ebfac6884af5af89d3aad2f3948126865ca0ee84b066516629ac0e091fe6"),
    "r6c3": ("left bracket", "60b18271523d8e06c418f6ae8618dff98bab22dd3de28ec0ee07f93689c73ed8"),
    "r6c4": ("Euler e", "e24ba2559b4c766984abf729fc6d9266e46b4bce1fdb306c71966cf2408c6dfa"),
    "r6c5": ("pi", "78034524c8d9f3a3231607c908029c43c2ef9591fa36b4961ae5205be76c10d1"),
    "r6c6": ("no visible change from empty editor", "c51890bf3fc99c227c155db4819b4ba8223ff26e2b409faa3e663060df9f82ad"),
}


def plot_hash(path: pathlib.Path) -> str:
    with Image.open(path) as screen:
        return hashlib.sha256(screen.convert("RGB").crop(
            (0, 28, 320, 218)).tobytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    work = run / "os-shift-meanings"
    work.mkdir(exist_ok=True)
    base_flash = work / "editor.flash"
    shutil.copyfile(run / "before-smartpad.flash", base_flash)
    editor = guest(work, "editor", base_flash, run / "home.state",
                   "enter wait=300", 300_000_000)
    baseline = plot_hash(work / "archive-xip-editor.png")
    if baseline != MEANINGS["r6c6"][1]:
        raise RuntimeError("stock calculator editor baseline changed")
    results = {}
    for key, (meaning, expected_hash) in MEANINGS.items():
        flash = work / f"{key}.flash"
        shutil.copyfile(base_flash, flash)
        guest(work, key, flash, editor,
              f"2nd {key} wait=300", 300_000_000)
        measured = plot_hash(work / f"archive-xip-{key}.png")
        if measured != expected_hash:
            raise RuntimeError(f"stock OS 2nd+{key} screen differs: {measured}")
        results[key] = {"observed_ui": meaning, "screen_plot_sha256": measured}
    report = {
        "firmware_version": "7.1.0.4421", "emulator_only": True,
        "native_os_editor": True, "shifted_keys": results,
        "guest_resets_each_step": 0, "physical_hardware": "untested",
        "evidence_dir": str(work),
    }
    (run / "os-shift-meanings-summary.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
