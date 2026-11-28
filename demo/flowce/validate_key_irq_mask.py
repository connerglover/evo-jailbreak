"""Compare FlowEVO's first key with and without emulator IRQ 13 during the hold."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from PIL import Image

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT

PROBE = ROOT / "target/release/probe_key_irq_mask.exe"
EDITOR_PIXELS = "424175098e19ce316b19367127ee6469ed3e335e1be67c56e3c472d6e8bd8913"


def run(command: list[str], log: pathlib.Path) -> str:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    output = result.stdout + result.stderr
    log.write_text(output, encoding="utf-8")
    if result.returncode:
        raise RuntimeError(f"{command[0]} failed: {output[-1200:]}")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path,
                        help="OS-owned FLOWRUN build's guest run directory")
    parser.add_argument("--output", type=pathlib.Path,
                        default=ROOT / ".build/flowce/key-irq-mask")
    args = parser.parse_args()
    source = args.run_dir.resolve()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((ROOT / "deliver/FLOWRUN/manifest.json").read_text())
    image = (source / "attempt-0.bin").read_bytes()
    image_hash = hashlib.sha256(image).hexdigest()
    if image_hash != manifest["image_sha256"]:
        raise RuntimeError("source is not the physically tried FLOWRUN image")
    state = source / "startup-progress-0.state"
    source_flash = source / "before-smartpad.flash"
    if not state.is_file() or source_flash.read_bytes()[16:].find(image) < 0:
        raise RuntimeError("splash state or matching Archive image is missing")
    run(["cargo", "build", "--release", "--bin", "probe_key_irq_mask"],
        out / "build.log")
    cases: dict[str, dict[str, object]] = {}
    for mode in ("control", "mask"):
        flash = out / f"{mode}.flash"
        saved = out / f"{mode}.state"
        screen = out / f"{mode}.png"
        shutil.copyfile(source_flash, flash)
        trace = run([str(PROBE), str(flash), str(state), "5", mode, str(saved)],
                    out / f"{mode}.log")
        if (f"mode={mode} irq13_before=true irq13_active_before=false" not in trace or
                f"irq13_pending_after_hold={'true' if mode == 'mask' else 'false'}" not in trace or
                "irq13_after=true" not in trace or "aircr_resets=0" not in trace or
                "stop=CycleLimit" not in trace):
            raise RuntimeError(f"{mode} IRQ state or run result changed")
        screenshot_log = run([str(CLI), "run", str(BUNDLE),
                              "--flash-file", str(flash), "--load-state", str(saved),
                              "--max-cycles", "1", "--screenshot", str(screen)],
                             out / f"{mode}-screen.log")
        if "resets: 0 (" not in screenshot_log:
            raise RuntimeError(f"{mode} reset during screenshot capture")
        with Image.open(screen) as img:
            pixels = hashlib.sha256(img.convert("RGB").tobytes()).hexdigest()
        if pixels != EDITOR_PIXELS:
            raise RuntimeError(f"{mode} did not reach the reviewed editor: {pixels}")
        cases[mode] = {
            "irq13_enabled_before_and_after": True,
            "irq13_masked_during_key_hold": mode == "mask",
            "irq13_pending_after_key_hold": mode == "mask",
            "editor_pixels_sha256": pixels,
            "aircr_system_resets": 0,
        }
    report = {
        "firmware_version": "7.1.0.4421",
        "image_sha256": image_hash,
        "emulator_only": True,
        "physical_hardware_tested": False,
        "key": "5",
        "key_hold_ms": 50,
        "irq_number": 13,
        "cases": cases,
        "conclusion": "direct keypad polling reached the same editor with IRQ 13 masked during the key hold in this emulator replay",
        "hardware_reset_cause_identified": False,
    }
    (out / "verify.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
