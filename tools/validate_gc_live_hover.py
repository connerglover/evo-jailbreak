"""Sample EvoColor's idle icon across live post-GC redraw intervals."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import tempfile

from PIL import Image

from audit_launcher_registry import ROOT, audit
from validate_archive_wrap import run


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("post_gc_flash", type=Path)
    parser.add_argument("live_home_state", type=Path)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="gc-live-hover-", dir=ROOT / ".build"))
    source = args.post_gc_flash.resolve()
    flash = output / "selected.flash"
    shutil.copyfile(source, flash)
    selected_state = output / "selected.state"
    selected_screen = output / "selected.png"
    selected_report = run(output / "selected.txt", str(cli), "run", str(bundle),
                          "--flash-file", str(flash), "--load-state",
                          str(args.live_home_state.resolve()), "--keys",
                          "down down down down wait=200", "--max-cycles", "500000000",
                          "--save-state", str(selected_state),
                          "--screenshot", str(selected_screen))
    if ("resets: 0 " not in selected_report or
            Image.open(selected_screen).convert("RGB").getpixel((55, 180)) !=
            (0, 255, 255)):
        raise RuntimeError("selected icon did not start cyan")
    samples = []
    for milliseconds in (10, 20, 30, 40, 50, 75, 100, 150, 200,
                         250, 300, 350, 400, 450, 500):
        trial = output / f"idle-{milliseconds}.flash"
        shutil.copyfile(flash, trial)
        screenshot = output / f"idle-{milliseconds}.png"
        report = run(output / f"idle-{milliseconds}.txt", str(cli), "run",
                     str(bundle), "--flash-file", str(trial), "--load-state",
                     str(selected_state), "--keys", f"up wait={milliseconds}",
                     "--max-cycles", "500000000", "--screenshot", str(screenshot))
        pixel = Image.open(screenshot).convert("RGB").getpixel((55, 180))
        samples.append({"milliseconds": milliseconds, "icon_pixel": pixel,
                        "guest_resets": 0 if "resets: 0 " in report else None})
        if "resets: 0 " not in report or pixel != (0, 105, 214):
            raise RuntimeError(f"idle icon changed at {milliseconds} ms: {pixel}")
    result = {"samples": samples, "scope": "live post-GC emulator RAM state",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
