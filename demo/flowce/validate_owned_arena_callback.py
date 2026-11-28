"""Validate the OS allocator probe after guest SmartPad launch, then cleanup."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import shutil
import sys
import tempfile

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT

sys.path.insert(0, str(ROOT / "tools"))
from validate_launcher_hook import check_firmware, read_word
from validate_shell import checked

EMU = ROOT.parent / "ti84evo-emu"
SENDER = EMU / "target/release/evo-jailbreak.exe"
NATIVE_SENDER = EMU / "target/release/send_native.exe"
BUILD = ROOT / ".build/flowce/owned-arena-kit"
SLOT = 0x200A75E0
DESCRIPTOR_SLOT = 0x2009B21C
MARKER = 0x2009C798


def step(run: pathlib.Path, flash: pathlib.Path, previous: pathlib.Path,
         label: str, keys: str, cycles: int,
         trace_range: str | None = None) -> tuple[pathlib.Path, str]:
    state = run / f"{label}.state"
    command = [str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
               "--load-state", str(previous), "--keys", keys,
               "--max-cycles", str(cycles), "--save-state", str(state),
               "--screenshot", str(run / f"{label}.png")]
    if trace_range:
        command += ["--trace-range", trace_range]
    output = checked(command, ROOT)
    (run / f"{label}.trace.txt").write_text(output, encoding="utf-8")
    if "stop: cycle-limit" not in output or "resets: 0 (" not in output:
        raise RuntimeError(f"guest did not finish {label} cleanly: {output[-800:]}")
    return state, output


def word(flash: pathlib.Path, state: pathlib.Path, address: int) -> int:
    return read_word(str(CLI), BUNDLE, flash, state, address)[0]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample-source", type=pathlib.Path,
                        default=ROOT / "demo/flowce/phase2_owned_arena.cc")
    parser.add_argument("--build-output", type=pathlib.Path, default=BUILD)
    args = parser.parse_args()
    sample_source = args.sample_source.resolve()
    build = args.build_output.resolve()
    check_firmware(BUNDLE)
    env = os.environ.copy()
    env["CARGO_TARGET_DIR"] = str(EMU / "target")
    checked(["cargo", "build", "--release", "-p", "evo-cli"], EMU, env)
    checked(["cargo", "build", "--release", "--bin", "evo-jailbreak",
             "--bin", "send_native"], ROOT, env)
    checked([sys.executable, str(ROOT / "demo/flowce/build_phase2.py"),
             "--output", str(build), "--sample-source", str(sample_source),
             "--owned-arena-probe"], ROOT)
    run = pathlib.Path(tempfile.mkdtemp(prefix="owned-arena-callback-",
                                       dir=ROOT / ".build/flowce"))
    flash = run / "calc.flash"
    checked([str(CLI), "provision", str(BUNDLE), "--flash-file", str(flash)], ROOT)
    for name in ("EV2DATA", "EV2CODE"):
        checked([str(NATIVE_SENDER), str(BUNDLE), str(flash),
                 str(build / f"{name}.8mp2"), str(run / f"{name}.state")], ROOT)
    sent = run / "sent.state"
    checked([str(SENDER), str(BUNDLE), str(flash), str(build / "EV2LOAD.py"),
             "EV2LOAD", str(sent)], ROOT)
    listing, _ = step(run, flash, sent, "listing",
                      "on wait=300 right right right down down enter wait=300",
                      450_000_000)
    installed, _ = step(run, flash, listing, "install",
                        "enter wait=500", 180_000_000)
    if word(flash, installed, SLOT) != 0x2009C7A0 or word(flash, installed, MARKER) != 0:
        raise RuntimeError("installer did not install guarded SmartPad callback")
    prompt, _ = step(run, flash, installed, "quit-prompt",
                     "on wait=300", 120_000_000)
    home, _ = step(run, flash, prompt, "home", "enter wait=300", 120_000_000)
    if word(flash, home, DESCRIPTOR_SLOT) != 0:
        raise RuntimeError("category 0 slot occupied before SmartPad")
    pad, allocation = step(run, flash, home, "smartpad-allocation",
                           "down down down right right enter wait=300",
                           300_000_000, "00451020..00451040")
    if "N 00451020:" not in allocation:
        raise RuntimeError("SmartPad callback did not reach OS allocation wrapper")
    if word(flash, pad, MARKER) != 91 or word(flash, pad, DESCRIPTOR_SLOT) != 0:
        raise RuntimeError("SmartPad allocator probe or release did not pass")
    release_flash = run / "release.flash"
    shutil.copyfile(flash, release_flash)
    _, release = step(run, release_flash, home, "smartpad-release",
                      "down down down right right enter wait=300",
                      300_000_000, "0044ec6c..0044ed32")
    if "N 0044ec6c:" not in release:
        raise RuntimeError("SmartPad callback did not reach firmware release")
    left, _ = step(run, flash, pad, "leave", "yequ wait=300", 120_000_000)
    again, _ = step(run, flash, left, "listing-again",
                    "right right right down down enter wait=300", 300_000_000)
    cleanup, _ = step(run, flash, again, "cleanup",
                      "enter wait=500", 180_000_000)
    if word(flash, cleanup, SLOT) != 0x00674390 or word(flash, cleanup, MARKER) != 0:
        raise RuntimeError("installer failed to restore original SmartPad")
    report = {"os_version": "7.1.0.4421", "guest_facing_delivery": True,
              "firmware_allocation_traced": True, "firmware_release_traced": True,
              "callback_marker": 91, "category0_slot_after": "0x00000000",
              "original_smartpad_restored": True, "aircr_resets": 0,
              "physical_hardware_tested": False,
              "sample_sha256": hashlib.sha256(sample_source.read_bytes()).hexdigest(),
              "code_sha256": hashlib.sha256((build / "sample.text").read_bytes()).hexdigest(),
              "bundle_sha256": hashlib.sha256(BUNDLE.read_bytes()).hexdigest(),
              "evidence_dir": str(run)}
    (run / "summary.json").write_text(json.dumps(report, indent=2) + "\n",
                                      encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
