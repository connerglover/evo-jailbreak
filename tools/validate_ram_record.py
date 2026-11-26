"""Reproduce the failed OS 7.1 launcher probe using a Python-owned RAM record."""

from __future__ import annotations

import argparse
import os
import pathlib
import re
import sys
import tempfile

from build import ROOT
from validate_launcher_hook import check_firmware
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
             cycles: int, trace: bool = False) -> tuple[pathlib.Path, str]:
        state = output / f"{label}.state"
        command = [
            cli, "run", str(bundle), "--flash-file", str(flash),
            "--load-state", str(previous), "--keys", keys,
            "--max-cycles", str(cycles), "--save-state", str(state),
            "--screenshot", str(output / f"{label}.png"),
        ]
        if trace:
            command.extend(["--trace-range", "20000000..20180000"])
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
    prompt, result = step("prompt", run, "on wait=300", 120_000_000)
    if "resets: 0" not in result:
        raise RuntimeError(f"reset before Python exit confirmation: {result}")
    _, result = step("exit", prompt, "enter wait=300", 120_000_000, True)
    if "resets: 1" not in result:
        raise RuntimeError(f"expected reset on exit did not occur: {result}")
    if re.search(r"N 20[0-9a-f]{6}: movs r0, #9[123]", result):
        raise RuntimeError("RAM callback unexpectedly ran before reset")
    print(f"confirmed emulator reset on Python exit with RAM app record; evidence: {output}")


if __name__ == "__main__":
    main()
