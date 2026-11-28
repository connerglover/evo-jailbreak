"""Replay a bounded native SmartPad angle probe in all Evo OS modes."""

from __future__ import annotations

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
from demo.flowce.validate_owned_arena_callback import (
    EMU, MARKER, NATIVE_SENDER, SENDER, SLOT, step, word,
)

sys.path.insert(0, str(ROOT / "tools"))
from validate_launcher_hook import check_firmware
from validate_shell import checked

DEMO = ROOT / "demo/flowce"
SOURCE = DEMO / "phase2_angle_mode_probe.cc"
BUILD = ROOT / ".build/flowce/angle-mode-kit"
FLAGS = (0x200a89f8, 0x200a8a04, 0x200a8a10)


def main() -> None:
    check_firmware(BUNDLE)
    env = os.environ.copy()
    env["CARGO_TARGET_DIR"] = str(EMU / "target")
    checked(["cargo", "build", "--release", "-p", "evo-cli"], EMU, env)
    checked(["cargo", "build", "--release", "--bin", "evo-jailbreak",
             "--bin", "send_native"], ROOT, env)
    checked([sys.executable, str(DEMO / "build_phase2.py"),
             "--output", str(BUILD), "--sample-source", str(SOURCE),
             "--angle-mode-probe"], ROOT)
    manifest = json.loads((BUILD / "manifest.json").read_text())
    if not manifest["angle_mode_probe"] or manifest["code_bytes"] > 4096:
        raise RuntimeError("angle probe was not built as bounded native code")
    run = pathlib.Path(tempfile.mkdtemp(prefix="angle-callback-", dir=ROOT / ".build/flowce"))
    flash = run / "calc.flash"
    checked([str(CLI), "provision", str(BUNDLE), "--flash-file", str(flash)], ROOT)
    for name in ("EV2DATA", "EV2CODE"):
        checked([str(NATIVE_SENDER), str(BUNDLE), str(flash),
                 str(BUILD / f"{name}.8mp2"), str(run / f"{name}.state")], ROOT)
    sent = run / "sent.state"
    checked([str(SENDER), str(BUNDLE), str(flash), str(BUILD / "EV2LOAD.py"),
             "EV2LOAD", str(sent)], ROOT)
    listing, _ = step(run, flash, sent, "listing",
                      "on wait=300 right right right down down enter wait=300", 450_000_000)
    installed, _ = step(run, flash, listing, "install", "enter wait=500", 180_000_000)
    if word(flash, installed, SLOT) != 0x2009c7a0 or word(flash, installed, MARKER) != 0:
        raise RuntimeError("installer did not install a clean SmartPad callback")
    prompt, _ = step(run, flash, installed, "quit-prompt", "on wait=300", 120_000_000)
    home, _ = step(run, flash, prompt, "home", "enter wait=300", 120_000_000)
    callback = word(flash, installed, 0x2009c7ac) & ~1
    if not 0x00680000 <= callback < 0x01000000:
        raise RuntimeError(f"callback points outside Archive: {callback:#x}")

    observations = {}
    for mode, expected_marker, expected_flags in (
            ("radian", 91, (0, 0, 0)),
            ("degree", 92, (0, 1, 0)),
            ("gradian", 93, (0, 0, 1))):
        branch_flash = run / f"{mode}.flash"
        shutil.copyfile(flash, branch_flash)
        branch_home = home
        if mode != "radian":
            mode_open, _ = step(run, branch_flash, branch_home, f"{mode}-os-mode",
                                "enter wait=300 mode wait=300", 600_000_000)
            selected, _ = step(run, branch_flash, mode_open, f"{mode}-os-degree",
                               "right enter wait=300 mode wait=300", 600_000_000)
            if mode == "gradian":
                selected, _ = step(run, branch_flash, selected,
                                   f"{mode}-os-selected",
                                   "left enter wait=300 mode wait=300", 600_000_000)
            branch_home, _ = step(run, branch_flash, selected, f"{mode}-home",
                                  "on wait=300", 300_000_000)
        flags = tuple(word(branch_flash, branch_home, address) & 255 for address in FLAGS)
        if flags != expected_flags:
            raise RuntimeError(f"{mode}: OS indicators {flags} != {expected_flags}")
        pad, trace = step(run, branch_flash, branch_home, f"{mode}-smartpad",
                          "down down down right right enter wait=300", 300_000_000,
                          f"{callback:08x}..{callback + manifest['code_bytes']:08x}")
        if (word(branch_flash, pad, MARKER) != expected_marker or
                f"N {callback:08x}:" not in trace):
            raise RuntimeError(f"{mode}: native callback did not return {expected_marker}")
        left, _ = step(run, branch_flash, pad, f"{mode}-leave", "yequ wait=300", 120_000_000)
        again, _ = step(run, branch_flash, left, f"{mode}-listing-again",
                        "right right right down down enter wait=300", 300_000_000)
        cleanup, _ = step(run, branch_flash, again, f"{mode}-cleanup",
                          "enter wait=500", 180_000_000)
        if word(branch_flash, cleanup, SLOT) != 0x00674390 or word(branch_flash, cleanup, MARKER):
            raise RuntimeError(f"{mode}: original SmartPad was not restored")
        observations[mode] = {"os_flags": list(flags), "native_marker": expected_marker,
                              "original_smartpad_restored": True,
                              "cleanup_screen_sha256": hashlib.sha256(
                                  (run / f"{mode}-cleanup.png").read_bytes()).hexdigest()}
    report = {"os_version": "7.1.0.4421", "guest_facing_delivery": True,
              "native_callback_traced": True, "callback_address": f"0x{callback:08x}",
              "code_bytes": manifest["code_bytes"], "observations": observations,
              "aircr_resets": 0, "physical_hardware_tested": False,
              "sample_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
              "code_sha256": manifest["code_sha256"],
              "bundle_sha256": hashlib.sha256(BUNDLE.read_bytes()).hexdigest(),
              "evidence_dir": str(run)}
    (run / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
