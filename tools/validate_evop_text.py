"""Build and exercise the SDK bitmap text example in the guest-installed runner."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image

from audit_launcher_registry import ROOT, audit
from build_evo_program import build
from validate_archive_wrap import HOME_SHA256, run


PIXELS = {
    (20, 30): (255, 255, 255),  # white title stroke
    (26, 30): (0, 0, 165),      # title cell gap
    (20, 60): (0, 255, 0),      # green first line
    (20, 72): (0, 255, 0),      # green line after newline
    (316, 238): (255, 0, 0),   # clipped red glyph
    (319, 238): (0, 0, 165),   # background beside clipped glyph
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installed_flash", type=Path,
                        help="guest-installed GcSdk16 emulator flash")
    args = parser.parse_args()
    source = args.installed_flash.resolve()
    if not source.is_file():
        parser.error(f"missing installed flash: {source}")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-text-", dir=ROOT / ".build"))
    built = build(ROOT / "sdk/examples/text_panel.c", output / "text_panel.evop",
                  output / "TEXTPNL.py", linked=True)
    process = subprocess.run(
        [sys.executable, str(ROOT / "tools/emulate_evop.py"),
         str(output / "TEXTPNL.py"), "--name", "TEXTPNL",
         "--installed-flash", str(source)], cwd=ROOT, capture_output=True, text=True)
    if process.returncode:
        raise RuntimeError(process.stdout + process.stderr)
    launched = json.loads(process.stdout)
    evidence = Path(launched["evidence_dir"])
    image = Image.open(launched["program_screenshot"]).convert("RGB")
    observed = {f"{x},{y}": image.getpixel((x, y)) for x, y in PIXELS}
    for point, expected in PIXELS.items():
        if image.getpixel(point) != expected:
            raise RuntimeError(f"text pixel {point}: {image.getpixel(point)} != {expected}")
    exit_screen = output / "exit.png"
    report = run(output / "exit.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(evidence / "working.flash"),
                 "--load-state", launched["program_state"],
                 "--keys", "yequ wait=300", "--max-cycles", "300000000",
                 "--screenshot", str(exit_screen))
    exit_hash = hashlib.sha256(exit_screen.read_bytes()).hexdigest()
    if "resets: 0 " not in report or exit_hash != HOME_SHA256:
        raise RuntimeError("text example did not return to Home cleanly")
    summary = {"built": built, "text_pixels": observed, "exit_home": True,
               "scope": "guest-installed runner in disposable emulator flash",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
