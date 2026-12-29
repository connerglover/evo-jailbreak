"""Check GCBOOT's selected and idle icon pixels on installed emulator flash."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from PIL import Image

from audit_launcher_registry import ROOT, audit
from validate_archive_wrap import run
from validate_layout_app_installer import EVO_COLOR_SHA256


def rgb565(value: int) -> tuple[int, int, int]:
    r, g, b = value >> 11, (value >> 5) & 63, value & 31
    return ((r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installed_flash", type=Path)
    parser.add_argument("--selected-color", type=lambda value: int(value, 0),
                        default=0x07ff)
    parser.add_argument("--idle-color", type=lambda value: int(value, 0),
                        default=0x035a)
    parser.add_argument("--expect-app-sha256", default=EVO_COLOR_SHA256,
                        help="expected opened App screen; default is EvoColor fallback")
    args = parser.parse_args()
    if (not 0 <= args.selected_color <= 0xffff or
            not 0 <= args.idle_color <= 0xffff or
            args.selected_color == args.idle_color):
        parser.error("selected and idle colors must be distinct RGB565 values")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="gc-hover-icon-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(args.installed_flash.resolve(), flash)
    original = flash.read_bytes()
    steps = (
        ("cold", None, "wait=300", 700000000),
        ("selected", "cold", "down down down down wait=500", 400000000),
        ("idle", "selected", "up wait=500", 400000000),
        ("reselected", "idle", "down wait=500", 400000000),
        ("app", "reselected", "enter wait=500", 400000000),
    )
    reports = {}
    for label, source, keys, cycles in steps:
        command = [str(cli), "run", str(bundle), "--flash-file", str(flash)]
        if source is not None:
            command += ["--load-state", str(output / f"{source}.state")]
        command += ["--keys", keys, "--max-cycles", str(cycles),
                    "--save-state", str(output / f"{label}.state"),
                    "--screenshot", str(output / f"{label}.png")]
        report = run(output / f"{label}.txt", *command)
        if "stop: cycle-limit" not in report or "resets: 0 " not in report:
            raise RuntimeError(f"{label}: boot or navigation failed: {report}")
        reports[label] = hashlib.sha256((output / f"{label}.png").read_bytes()).hexdigest()
    selected = Image.open(output / "selected.png").convert("RGB")
    idle = Image.open(output / "idle.png").convert("RGB")
    again = Image.open(output / "reselected.png").convert("RGB")
    selected_rgb, idle_rgb = rgb565(args.selected_color), rgb565(args.idle_color)
    if (selected.getpixel((55, 180)) != selected_rgb or
            idle.getpixel((55, 180)) != idle_rgb or
            again.getpixel((55, 180)) != selected_rgb):
        raise RuntimeError("diamond color did not follow Home focus")
    changed = 0
    for y in range(167, 231):
        for x in range(23, 87):
            a, b, c = (image.getpixel((x, y)) for image in (selected, idle, again))
            if a != b:
                changed += 1
                if (a, b) != (selected_rgb, idle_rgb):
                    raise RuntimeError(f"unexpected icon pixel change at {x},{y}: {a}->{b}")
            if c != a:
                raise RuntimeError(f"reselected icon did not restore pixel {x},{y}")
    if changed < 500 or reports["app"] != args.expect_app_sha256.lower():
        raise RuntimeError("icon effect too small or EvoColor app screen changed")
    if flash.read_bytes()[16 + 0x380000:16 + 0x1000000] != original[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError("icon validation changed signed images or Archive")
    result = {"selected_rgb": selected_rgb, "idle_rgb": idle_rgb,
              "changed_icon_pixels": changed, "screenshots": reports,
              "archive_unchanged": True, "scope": "supplied disposable emulator flash only",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
