"""Check linked EVOP writable globals across callbacks and relaunch in emulator."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from audit_launcher_registry import ROOT, audit
from build_evo_program import build
from probe_evop_runner import launch
from validate_archive_wrap import HOME_SHA256


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installed_flash", type=Path)
    args = parser.parse_args()
    source = args.installed_flash.resolve()
    if not source.is_file():
        parser.error(f"missing installed flash: {source}")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-stateful-", dir=ROOT / ".build"))
    built = build(ROOT / "sdk/examples/stateful_counter.c",
                  output / "STATEFUL.evop", output / "STATEFUL.py", linked=True)
    process = subprocess.run(
        [sys.executable, str(ROOT / "tools/emulate_evop.py"),
         str(output / "STATEFUL.py"), "--name", "STATEFUL",
         "--installed-flash", str(source)], cwd=ROOT, capture_output=True, text=True)
    if process.returncode:
        raise RuntimeError(process.stdout + process.stderr)
    launched = json.loads(process.stdout)
    evidence = Path(launched["evidence_dir"])
    flash = evidence / "working.flash"
    from PIL import Image
    initial = Image.open(launched["program_screenshot"]).convert("RGB")
    if initial.getpixel((150, 80)) != (0, 255, 255):
        raise RuntimeError("initialized global did not render cyan")
    first = launch(output, "first-up", cli, bundle, flash,
                   Path(launched["program_state"]), "up wait=300")
    if first.getpixel((150, 80)) != (255, 0, 0):
        raise RuntimeError("first key callback did not use BSS state")
    second = launch(output, "second-up", cli, bundle, flash,
                    output / "first-up.state", "up wait=300")
    if second.getpixel((150, 80)) != (0, 255, 0):
        raise RuntimeError("mutable global did not persist across callbacks")
    launch(output, "exit", cli, bundle, flash,
           output / "second-up.state", "yequ wait=300")
    if hashlib.sha256((output / "exit.png").read_bytes()).hexdigest() != HOME_SHA256:
        raise RuntimeError("stateful example did not return Home")
    reopened = launch(output, "reopen", cli, bundle, flash,
                      output / "exit.state", "down down down down enter wait=300")
    if reopened.getpixel((150, 80)) != (0, 255, 255):
        raise RuntimeError("mutable globals did not reset on relaunch")
    result = {"built": built, "initial_rgb": [0, 255, 255],
              "first_key_rgb": [255, 0, 0], "second_key_rgb": [0, 255, 0],
              "reopened_rgb": [0, 255, 255], "exit_home": True,
              "scope": "guest-installed runner in disposable emulator flash",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
