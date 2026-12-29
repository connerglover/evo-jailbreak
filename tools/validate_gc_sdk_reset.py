"""Check the guest-installed runner and stock SmartPad after OS Reset RAM."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from probe_launcher_capacity import read_ram
from validate_archive_wrap import HOME_SHA256, run
from validate_layout_app_installer import EVO_COLOR_SHA256
from validate_ram_reset_menu import SCREENS
from validate_unsigned_archive_app import SMARTPAD_OPEN_SHA256


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installed_flash", type=Path)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="gc-sdk-reset-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(args.installed_flash.resolve(), flash)
    original = flash.read_bytes()
    cold = output / "cold.state"
    report = run(output / "cold.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--max-cycles", "700000000",
                 "--save-state", str(cold), "--screenshot", str(output / "cold.png"))
    if ("resets: 0 " not in report or
            hashlib.sha256((output / "cold.png").read_bytes()).hexdigest() != HOME_SHA256):
        raise RuntimeError("runner did not cold boot before Reset RAM")
    stages = (
        ("memory", "cold", "wait=2500 2nd toggle wait=500", 850000000, 0),
        ("reset_menu", "memory", "7 wait=500", 300000000, 0),
        ("confirm", "reset_menu", "1 wait=500", 300000000, 0),
        ("cleared", "confirm", "2 wait=1000", 600000000, 1),
        ("home", "cleared", "enter wait=300", 300000000, 1),
    )
    for label, previous, keys, cycles, resets in stages:
        state, screen = output / f"{label}.state", output / f"{label}.png"
        report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state",
                     str(output / f"{previous}.state"), "--keys", keys,
                     "--max-cycles", str(cycles), "--save-state", str(state),
                     "--screenshot", str(screen))
        expected = HOME_SHA256 if label == "home" else SCREENS[label]
        if (f"resets: {resets} " not in report or
                hashlib.sha256(screen.read_bytes()).hexdigest() != expected):
            raise RuntimeError(f"Reset RAM stage {label} changed")
    if flash.read_bytes()[16 + 0x380000:16 + 0x1000000] != original[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError("Reset RAM changed signed images or Archive")
    ram = read_ram(cli, bundle, flash, output / "home.state", {
        "runner": (0x2014060c, 4), "slot8": (0x200a75e0, 4)})
    if (int.from_bytes(ram["runner"], "little") != 0x20160001 or
            int.from_bytes(ram["slot8"], "little") != 0x20150040):
        raise RuntimeError("runner or SmartPad did not register after Reset RAM")
    for label, keys, expected in (
        ("color", "down down down down enter wait=300", EVO_COLOR_SHA256),
        ("smartpad", "down down down right right enter wait=300", SMARTPAD_OPEN_SHA256),
    ):
        trial = output / f"{label}.flash"
        shutil.copyfile(flash, trial)
        screen = output / f"{label}.png"
        report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(trial), "--load-state", str(output / "home.state"),
                     "--keys", keys, "--max-cycles", "300000000",
                     "--screenshot", str(screen))
        if ("resets: 1 " not in report or
                hashlib.sha256(screen.read_bytes()).hexdigest() != expected):
            raise RuntimeError(f"{label} failed after Reset RAM")
    summary = {"os_reset_ram": True, "runner_and_smartpad_registered": True,
               "evocolor_and_smartpad_opened": True,
               "archive_and_signed_images_unchanged": True,
               "scope": "synthetic emulator flash only", "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
