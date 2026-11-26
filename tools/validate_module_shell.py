"""Exercise archived native app modules through SmartPad in the emulator."""

from __future__ import annotations

import argparse
import hashlib
import os
import pathlib
import re
import sys
import tempfile

from build import ROOT
from validate_launcher_hook import check_firmware, read_word
from validate_shell import checked


BUNDLE = ROOT / "info" / "os-archives" / "TI84Evo_Bundle_7.1.0.4421.84b2"
SAMPLES = (
    ("answer.c", "ANSWER C", "RETURNS 42", 42),
    ("ninety_nine.S", "NINETY NINE ASM", "THUMB ASM", 99),
    ("sum.c", "SUM C", "LOOP AND STACK", 42),
    ("fibonacci.c", "FIBONACCI", "TWELFTH TERM", 144),
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emulator", type=pathlib.Path, default=ROOT.parent / "ti84evo-emu")
    parser.add_argument("--bundle", type=pathlib.Path, default=BUNDLE)
    parser.add_argument("--mpy-cross", type=pathlib.Path, required=True)
    args = parser.parse_args()
    emulator, bundle = args.emulator.resolve(), args.bundle.resolve()
    if not emulator.is_dir() or not bundle.is_file() or not args.mpy_cross.is_file():
        parser.error("emulator, OS bundle, or MPY v5 compiler is missing")
    check_firmware(bundle)
    env = os.environ.copy()
    env["CARGO_TARGET_DIR"] = str(emulator / "target")
    checked(["cargo", "build", "--release", "-p", "evo-cli"], emulator, env)
    checked(["cargo", "build", "--release", "--bin", "evo-jailbreak",
             "--bin", "send_native"], ROOT, env)
    cli = str(emulator / "target" / "release" / "evo-cli.exe")
    sender = str(emulator / "target" / "release" / "evo-jailbreak.exe")
    native_sender = str(emulator / "target" / "release" / "send_native.exe")
    output = pathlib.Path(tempfile.mkdtemp(prefix="module-shell-", dir=ROOT / ".build"))
    program = output / "MODSHEL.py"
    checked([sys.executable, str(ROOT / "tools" / "build_module_shell.py"),
             "--output", str(program)], ROOT)
    shell = (ROOT / ".build" / "module_shell.bin").read_bytes()
    code_offsets = []
    next_code = (len(shell) + 3) & ~3
    packages = []
    for index, (source, name, description, _) in enumerate(SAMPLES, 1):
        package = output / f"EVAPP{index}.8mp2"
        checked([sys.executable, str(ROOT / "tools" / "pack_native_app.py"),
                 str(ROOT / "payload" / source), "--slot", str(index),
                 "--name", name, "--desc", description,
                 "--mpy-cross", str(args.mpy_cross),
                 "--output", str(package)], ROOT)
        built = (ROOT / ".build" / f"EVAPP{index}" / "payload.bin").read_bytes()
        code_offsets.append(next_code)
        next_code = (next_code + len(built) + 3) & ~3
        packages.append(package)
    flash = output / "calc.flash"
    checked([cli, "provision", str(bundle), "--flash-file", str(flash)], ROOT)

    def send_packages(count: int) -> pathlib.Path:
        state = output / f"sent-{count}.state"
        for index, package in enumerate(packages[:count], 1):
            checked([native_sender, str(bundle), str(flash), str(package),
                     str(output / f"module-{count}-{index}.state")], ROOT)
        checked([sender, str(bundle), str(flash), str(program), "MODSHEL", str(state)], ROOT)
        return state

    def step(label: str, previous: pathlib.Path, keys: str,
             cycles: int, trace_range: str | None = None) -> tuple[pathlib.Path, str]:
        state = output / f"{label}.state"
        command = [cli, "run", str(bundle), "--flash-file", str(flash),
                   "--load-state", str(previous), "--keys", keys,
                   "--max-cycles", str(cycles), "--save-state", str(state),
                   "--screenshot", str(output / f"{label}.png")]
        if trace_range:
            command.extend(["--trace-range", trace_range])
        report = checked(command, ROOT)
        (output / f"{label}.txt").write_text(report, encoding="utf-8")
        if "stop: cycle-limit" not in report or "resets: 0" not in report:
            raise RuntimeError(f"guest did not complete {label}: {report[-500:]}")
        return state, report

    def word(state: pathlib.Path, address: int) -> int:
        return read_word(cli, bundle, flash, state, address)[0]

    sent = send_packages(3)
    listing, _ = step("listing", sent,
                      "on wait=300 right right right down down enter wait=300", 450_000_000)
    first, trace = step("install", listing, "enter wait=500", 180_000_000,
                        "20000000..20180000")
    if not re.search(r"N 20[0-9a-f]{6}: movs r0, #85", trace):
        raise RuntimeError("native installer did not return 42")
    if (word(first, 0x200A75E0), word(first, 0x200ABE80),
            word(first, 0x200ABE84), word(first, 0x200ABFFC)) != (
                0x2009C7A0, 0x31564F45, 3, 0xA5A5A5A5):
        raise RuntimeError("three-app catalog was not installed")
    prompt, _ = step("quit-prompt", first, "on wait=300", 120_000_000)
    home, _ = step("home", prompt, "enter wait=300", 120_000_000)
    menu, trace = step("menu", home,
                       "down down down right right enter wait=300", 300_000_000,
                       "200ab000..200ab020")
    if "N 200ab000:" not in trace or word(menu, 0x2009C798) != 95:
        raise RuntimeError("native SmartPad callback did not run")
    current = menu
    for index, (_, _, _, expected) in enumerate(SAMPLES[:3]):
        label = ("answer", "asm", "sum")[index]
        address = 0x200AB000 + code_offsets[index]
        keys = "enter wait=300" if index == 0 else "down enter wait=300"
        current, trace = step(label, current, keys, 120_000_000,
                              f"{address:08x}..{address + 0x30:08x}")
        if f"N {address:08x}:" not in trace or (
                word(current, 0x2009C7B4), word(current, 0x2009C7B8)) != (
                index, expected):
            raise RuntimeError(f"native sample {label} did not return {expected}")
    home, _ = step("leave", current, "yequ wait=300", 120_000_000)
    listing, _ = step("listing-again", home,
                      "right right right down down enter wait=300", 300_000_000)
    cleanup, trace = step("cleanup", listing, "enter wait=500", 180_000_000,
                          "20000000..20180000")
    if not re.search(r"N 20[0-9a-f]{6}: movs r0, #191", trace) or (
            word(cleanup, 0x200A75E0), word(cleanup, 0x200ABE84)) != (
            0x00674390, 0):
        raise RuntimeError("native hook cleanup failed")

    # A new archive module is sent after a fresh boot. The Python shell file
    # remains byte-identical; rerunning it discovers the fourth program.
    program_hash = hashlib.sha256(program.read_bytes()).digest()
    checked([native_sender, str(bundle), str(flash), str(packages[3]),
             str(output / "module-four.state")], ROOT)
    sent = output / "sent-four.state"
    checked([sender, str(bundle), str(flash), str(program), "MODSHEL", str(sent)], ROOT)
    if hashlib.sha256(program.read_bytes()).digest() != program_hash:
        raise RuntimeError("the shell changed while adding an app")
    listing, _ = step("listing-four", sent,
                      "on wait=300 right right right down down enter wait=300", 450_000_000)
    installed, trace = step("install-four", listing, "enter wait=500", 180_000_000,
                            "20000000..20180000")
    if not re.search(r"N 20[0-9a-f]{6}: movs r0, #85", trace) or (
            word(installed, 0x200ABE84) != 4):
        raise RuntimeError("fourth archived app was not discovered")
    prompt, _ = step("quit-four", installed, "on wait=300", 120_000_000)
    home, _ = step("home-four", prompt, "enter wait=300", 120_000_000)
    menu, _ = step("menu-four", home,
                   "down down down right right enter wait=300", 300_000_000)
    address = 0x200AB000 + code_offsets[3]
    ran, trace = step("fibonacci", menu, "down down down enter wait=300",
                      120_000_000, f"{address:08x}..{address + 0x30:08x}")
    if f"N {address:08x}:" not in trace or (
            word(ran, 0x2009C7B4), word(ran, 0x2009C7B8)) != (3, 144):
        raise RuntimeError("fourth native app did not return 144")
    home, _ = step("leave-four", ran, "yequ wait=300", 120_000_000)
    listing, _ = step("listing-final", home,
                      "right right right down down enter wait=300", 300_000_000)
    cleanup, trace = step("cleanup-four", listing, "enter wait=500",
                          180_000_000, "20000000..20180000")
    if not re.search(r"N 20[0-9a-f]{6}: movs r0, #191", trace) or (
            word(cleanup, 0x200A75E0), word(cleanup, 0x200ABE84)) != (
            0x00674390, 0):
        raise RuntimeError("four-app hook cleanup failed")
    print(f"verified archived native app modules, cold-boot rediscovery, UI, and cleanup; evidence: {output}")


if __name__ == "__main__":
    main()
