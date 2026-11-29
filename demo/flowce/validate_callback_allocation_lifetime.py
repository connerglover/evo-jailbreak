"""Show that an OS allocation can survive one SmartPad callback and be released in another."""

from __future__ import annotations

import pathlib
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile

from PIL import Image

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT
from demo.flowce.validate_owned_arena_callback import (
    DESCRIPTOR_SLOT, EMU, MARKER, NATIVE_SENDER, SENDER, SLOT, step, word,
)

SAMPLE = ROOT / "demo/flowce/phase2_callback_lifetime.cc"
SMARTPAD_RGB = "7c8cd133c07867c7a17f5b38ec478a2436111fda1687b375641916b5a57c8162"


def command(argv: list[str], cwd: pathlib.Path, log: pathlib.Path,
            env: dict[str, str] | None = None) -> str:
    result = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True)
    output = result.stdout + result.stderr
    log.write_text(output, encoding="utf-8")
    if result.returncode:
        raise RuntimeError(f"command failed: {log}: {output[-900:]}")
    return output


def guest_stop(run: pathlib.Path, flash: pathlib.Path, source: pathlib.Path,
               label: str, option: list[str], keys: str, cycles: int) -> tuple[pathlib.Path, str]:
    state = run / f"{label}.state"
    output = command([str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
                      "--load-state", str(source), f"--keys={keys}",
                      "--max-cycles", str(cycles), *option,
                      "--save-state", str(state)], ROOT, run / f"{label}.log")
    if "resets: 0 (" not in output:
        raise RuntimeError(f"guest reset during {label}: {output[-400:]}")
    return state, output


def rgb_hash(path: pathlib.Path) -> str:
    with Image.open(path) as image:
        return hashlib.sha256(image.convert("RGB").tobytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=pathlib.Path,
                        default=ROOT / ".build/flowce/callback-lifetime-kit")
    parser.add_argument("--allocation-bytes", type=int, default=32768,
                        help="OS allocation held across callbacks")
    args = parser.parse_args()
    kit = args.output.resolve()
    kit.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["CARGO_TARGET_DIR"] = str(EMU / "target")
    command(["cargo", "build", "--release", "-p", "evo-cli"], EMU,
            kit / "emulator-build.log", env)
    command(["cargo", "build", "--release", "--bin", "evo-jailbreak",
             "--bin", "send_native"], ROOT, kit / "sender-build.log", env)
    command([sys.executable, str(ROOT / "demo/flowce/build_phase2.py"),
             "--output", str(kit), "--sample-source", str(SAMPLE),
             "--callback-lifetime-probe", "--callback-lifetime-bytes",
             str(args.allocation_bytes)],
            ROOT, kit / "native-build.log")
    manifest = json.loads((kit / "manifest.json").read_text())
    if manifest.get("callback_lifetime_bytes") != args.allocation_bytes:
        raise RuntimeError("callback lifetime kit has the wrong allocation size")

    run = pathlib.Path(tempfile.mkdtemp(prefix="callback-lifetime-",
                                        dir=ROOT / ".build/flowce"))
    flash = run / "calc.flash"
    command([str(CLI), "provision", str(BUNDLE), "--flash-file", str(flash)],
            ROOT, run / "provision.log")
    for name in ("EV2DATA", "EV2CODE"):
        command([str(NATIVE_SENDER), str(BUNDLE), str(flash),
                 str(kit / f"{name}.8mp2"), str(run / f"{name}.state")],
                ROOT, run / f"{name}.log")
    sent = run / "sent.state"
    command([str(SENDER), str(BUNDLE), str(flash), str(kit / "EV2LOAD.py"),
             "EV2LOAD", str(sent)], ROOT, run / "python.log")
    listing, _ = step(run, flash, sent, "listing",
                      "on wait=300 right right right down down enter wait=300", 450_000_000)
    installed, _ = step(run, flash, listing, "installed", "enter wait=500", 180_000_000)
    if word(flash, installed, SLOT) != 0x2009C7A0:
        raise RuntimeError("guest loader did not install SmartPad callback")
    prompt, _ = step(run, flash, installed, "quit-prompt", "on wait=300", 120_000_000)
    home, _ = step(run, flash, prompt, "home", "enter wait=300", 120_000_000)
    if word(flash, home, DESCRIPTOR_SLOT):
        raise RuntimeError("category 0 allocation already occupied at Home")

    first, first_log = guest_stop(
        run, flash, home, "first-marker",
        ["--watch-write", f"{MARKER:08x}"],
        "down down down right right enter", 300_000_000)
    first_match = re.search(r"stop: watchpoint pc=0x[0-9a-f]+ cycles=(\d+) "
                            r"addr=0x2009c798 dir=Write value=0x0000005c", first_log)
    descriptor = word(flash, first, DESCRIPTOR_SLOT)
    code_base = word(flash, first, 0x2009C7AC) & ~1
    if (not first_match or word(flash, first, MARKER) != 92 or not descriptor or
            not 0x00680000 <= code_base < 0x01000000):
        raise RuntimeError("first callback did not leave its OS allocation active")

    first_exit, exit_log = guest_stop(
        run, flash, first, "first-exit", ["--break", f"{code_base + 0x16:08x}"],
        "wait=10", 1_000_000)
    exit_match = re.search(rf"stop: breakpoint pc=0x{code_base + 0x16:08x} cycles=(\d+)",
                           exit_log)
    if not exit_match or word(flash, first_exit, DESCRIPTOR_SLOT) != descriptor:
        raise RuntimeError("allocation did not survive to the first callback return")

    second, second_log = guest_stop(
        run, flash, first_exit, "second-marker",
        ["--watch-write", f"{MARKER:08x}"], "-enter wait=300", 70_000_000)
    second_match = re.search(r"stop: watchpoint pc=0x[0-9a-f]+ cycles=(\d+) "
                             r"addr=0x2009c798 dir=Write value=0x0000005f", second_log)
    if (not second_match or word(flash, second, MARKER) != 95 or
            word(flash, second, DESCRIPTOR_SLOT) != 0):
        raise RuntimeError("second callback did not read and release the same allocation")
    first_cycle, exit_cycle, second_cycle = map(
        int, (first_match[1], exit_match[1], second_match[1]))
    if not first_cycle < exit_cycle < second_cycle:
        raise RuntimeError("callback/event order changed")

    settled, _ = step(run, flash, second, "settled", "wait=300", 100_000_000)
    if rgb_hash(run / "settled.png") != SMARTPAD_RGB:
        raise RuntimeError("usual SmartPad screen changed after second callback")
    left, _ = step(run, flash, settled, "left", "yequ wait=300", 120_000_000)
    again, _ = step(run, flash, left, "listing-again",
                    "right right right down down enter wait=300", 300_000_000)
    cleanup, _ = step(run, flash, again, "cleanup", "enter wait=500", 180_000_000)
    if word(flash, cleanup, SLOT) != 0x00674390:
        raise RuntimeError("loader did not restore original SmartPad slot")
    prompt_again, _ = step(run, flash, cleanup, "prompt-again", "on wait=300", 120_000_000)
    home_again, _ = step(run, flash, prompt_again, "home-again", "enter wait=300", 120_000_000)
    if word(flash, home_again, DESCRIPTOR_SLOT):
        raise RuntimeError("category 0 allocation remained after returning Home")
    reopened, _ = step(run, flash, home_again, "reopened",
                       "down down down right right enter wait=300", 300_000_000)
    if (word(flash, reopened, SLOT) != 0x00674390 or
            rgb_hash(run / "reopened.png") != SMARTPAD_RGB):
        raise RuntimeError("usual SmartPad did not reopen after cleanup")

    report = {
        "firmware_version": "7.1.0.4421", "physical_hardware_tested": False,
        "allocation_bytes": args.allocation_bytes,
        "guest_usb_delivery": True, "sample_sha256": hashlib.sha256(SAMPLE.read_bytes()).hexdigest(),
        "native_code_sha256": hashlib.sha256((kit / "sample.text").read_bytes()).hexdigest(),
        "first_callback_marker_cycle": first_cycle,
        "first_callback_exit_cycle": exit_cycle,
        "second_callback_release_cycle": second_cycle,
        "descriptor_while_first_callback_returns": f"0x{descriptor:08x}",
        "descriptor_after_second_callback": "0x00000000",
        "usual_smartpad_rgb_sha256": SMARTPAD_RGB,
        "original_smartpad_reopened": True, "guest_reset_count": 0,
    }
    (run / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
