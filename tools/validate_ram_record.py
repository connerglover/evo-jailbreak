"""Reproduce the failed OS 7.1 launcher probe using a Python-owned RAM record."""

from __future__ import annotations

import argparse
import os
import pathlib
import re
import shutil
import sys
import tempfile

from build import ROOT
from validate_launcher_hook import check_firmware, read_word
from validate_shell import checked


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emulator", type=pathlib.Path, default=ROOT.parent / "ti84evo-emu")
    parser.add_argument(
        "--bundle", type=pathlib.Path,
        default=ROOT / "info" / "os-archives" / "TI84Evo_Bundle_7.1.0.4421.84b2",
    )
    args = parser.parse_args()
    emulator, bundle = args.emulator.resolve(), args.bundle.resolve()
    if not emulator.is_dir() or not bundle.is_file():
        parser.error("emulator checkout or OS 7.1.0.4421 bundle is missing")
    check_firmware(bundle)
    env = os.environ.copy()
    env["CARGO_TARGET_DIR"] = str(emulator / "target")
    checked(["cargo", "build", "--release", "-p", "evo-cli"], emulator, env)
    checked(["cargo", "build", "--release"], ROOT, env)
    cli = str(emulator / "target" / "release" / "evo-cli.exe")
    sender = str(emulator / "target" / "release" / "evo-jailbreak.exe")
    output = pathlib.Path(tempfile.mkdtemp(prefix="launcher-ram-", dir=ROOT / ".build"))
    program = output / "RAMHOOK.py"
    checked([
        sys.executable, str(ROOT / "tools" / "build.py"),
        str(ROOT / "payload" / "launcher_ram_probe.S"), "--output", str(program),
    ], ROOT)
    flash = output / "calc.flash"
    sent = output / "sent.state"
    checked([cli, "provision", str(bundle), "--flash-file", str(flash)], ROOT)
    checked([sender, str(bundle), str(flash), str(program), "RAMHOOK", str(sent)], ROOT)

    def step(label: str, previous: pathlib.Path, keys: str,
             cycles: int, trace: bool = False,
             breakpoint: int | None = None) -> tuple[pathlib.Path, str]:
        state = output / f"{label}.state"
        command = [
            cli, "run", str(bundle), "--flash-file", str(flash),
            "--load-state", str(previous), "--keys", keys,
            "--max-cycles", str(cycles), "--save-state", str(state),
            "--screenshot", str(output / f"{label}.png"),
        ]
        if trace:
            command.extend(["--trace-range", "20000000..20180000"])
        if breakpoint is not None:
            command.extend(["--break", f"{breakpoint:x}"])
        result = checked(command, ROOT)
        (output / f"{label}.txt").write_text(result, encoding="utf-8")
        return state, result

    listing, _ = step(
        "listing", sent, "on wait=300 right right right down down enter wait=300",
        450_000_000,
    )
    run, trace = step("run", listing, "enter wait=500", 180_000_000, True)
    if not re.search(r"N 20[0-9a-f]{6}: str r2, \[r3\]", trace):
        raise RuntimeError("native RAM record was not installed")
    if not re.search(r"N 20[0-9a-f]{6}: movs r0, #85", trace):
        raise RuntimeError("RAM record probe did not return tagged integer 42")
    code = re.search(r"N (20[0-9a-f]{6}): ldr r3, \[pc, #144\]", trace)
    if not code:
        raise RuntimeError("could not locate payload code in guest trace")
    callback_word = int(code[1], 16) + 0x80 + 16
    prompt, result = step("prompt", run, "on wait=300", 120_000_000)
    if "resets: 0" not in result:
        raise RuntimeError(f"reset before Python exit confirmation: {result}")
    pre_exit_flash = output / "pre-exit.flash"
    shutil.copy2(flash, pre_exit_flash)
    slot, report = read_word(cli, bundle, pre_exit_flash, prompt)
    (output / "pre-exit-slot.txt").write_text(report, encoding="utf-8")
    if not 0x20000000 <= slot < 0x20180000:
        raise RuntimeError(f"record did not point into guest SRAM: {slot:#x}")
    callback, report = read_word(cli, bundle, pre_exit_flash, prompt, callback_word)
    (output / "pre-exit-callback.txt").write_text(report, encoding="utf-8")
    if callback != int(code[1], 16) + 0x69:
        raise RuntimeError(f"callback was corrupt before Python exit: {callback:#x}")

    fault, result = step(
        "fault", prompt, "enter wait=300", 120_000_000,
        breakpoint=0x100B2628,
    )
    if "stop: breakpoint pc=0x100b2628" not in result:
        raise RuntimeError(f"secure fault reset handler was not reached: {result}")
    callback, report = read_word(cli, bundle, flash, fault, callback_word)
    (output / "fault-callback.txt").write_text(report, encoding="utf-8")
    if callback != 3:
        raise RuntimeError(f"callback was not overwritten as observed: {callback:#x}")
    _, result = step("exit", fault, "wait=300", 120_000_000, True)
    if "resets: 1" not in result:
        raise RuntimeError(f"expected reset on exit did not occur: {result}")
    if re.search(r"N 20[0-9a-f]{6}: movs r0, #9[123]", result):
        raise RuntimeError("RAM callback unexpectedly ran before reset")
    print(f"confirmed overwritten RAM callback reached SecureFault reset; evidence: {output}")


if __name__ == "__main__":
    main()
