"""Verify the emulator-only native SmartPad menu and C/ASM sample apps."""

from __future__ import annotations

import argparse
import os
import pathlib
import re
import sys
import tempfile

from build import ROOT
from validate_launcher_hook import check_firmware, read_word
from validate_shell import checked


RECORD = 0x2009C7A0
MARKER = 0x2009C798
ARENA = 0x200AB000
SMARTPAD_SLOT = 0x200A75E0
SMARTPAD_RECORD = 0x00674390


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
    output = pathlib.Path(tempfile.mkdtemp(prefix="home-shell-", dir=ROOT / ".build"))
    program = output / "HOMESH.py"
    checked([
        sys.executable, str(ROOT / "tools" / "build_home_shell.py"),
        "--output", str(program),
    ], ROOT)
    symbols = checked(["arm-none-eabi-nm", "-n", str(ROOT / ".build" / "home_shell.elf")], ROOT)
    entry = {}
    for name in ("evo_app_0", "evo_app_1", "evo_app_2"):
        match = re.search(rf"^([0-9a-f]{{8}})\s+[Tt]\s+{name}$", symbols, re.MULTILINE)
        if not match:
            raise RuntimeError(f"native sample function was not linked: {name}")
        entry[name] = int(match[1], 16)
    flash = output / "calc.flash"
    sent = output / "sent.state"
    checked([cli, "provision", str(bundle), "--flash-file", str(flash)], ROOT)
    checked([sender, str(bundle), str(flash), str(program), "HOMESH", str(sent)], ROOT)

    def step(label: str, previous: pathlib.Path, keys: str,
             cycles: int, trace_range: str | None = None) -> tuple[pathlib.Path, str]:
        state = output / f"{label}.state"
        command = [
            cli, "run", str(bundle), "--flash-file", str(flash),
            "--load-state", str(previous), "--keys", keys,
            "--max-cycles", str(cycles), "--save-state", str(state),
            "--screenshot", str(output / f"{label}.png"),
        ]
        if trace_range:
            command.extend(["--trace-range", trace_range])
        result = checked(command, ROOT)
        (output / f"{label}.txt").write_text(result, encoding="utf-8")
        if "stop: cycle-limit" not in result or "resets: 0" not in result:
            raise RuntimeError(f"unexpected guest stop during {label}: {result[-500:]}")
        return state, result

    listing, _ = step(
        "listing", sent, "on wait=300 right right right down down enter wait=300",
        450_000_000,
    )
    slot, _ = read_word(cli, bundle, flash, listing, SMARTPAD_SLOT)
    marker, _ = read_word(cli, bundle, flash, listing, MARKER)
    if (slot, marker) != (SMARTPAD_RECORD, 0):
        raise RuntimeError(f"unexpected initial launcher state: {slot:#x}, {marker:#x}")
    arena_word, _ = read_word(cli, bundle, flash, listing, ARENA + 0xFFC)
    if arena_word != 0:
        raise RuntimeError(f"candidate arena not zero on fresh guest: {arena_word:#x}")

    first, trace = step("first-run", listing, "enter wait=500", 180_000_000,
                        "20000000..20180000")
    if not re.search(r"N 20[0-9a-f]{6}: movs r0, #85", trace):
        raise RuntimeError("native hook installer did not return 42")
    slot, _ = read_word(cli, bundle, flash, first, SMARTPAD_SLOT)
    if slot != RECORD:
        raise RuntimeError(f"launcher record was not installed: {slot:#x}")
    arena_word, _ = read_word(cli, bundle, flash, first, ARENA + 0xFFC)
    if arena_word != 0xA5A5A5A5:
        raise RuntimeError(f"arena tail was not filled: {arena_word:#x}")

    prompt, _ = step("quit-prompt", first, "on wait=300", 120_000_000)
    home, _ = step("home", prompt, "enter wait=300", 120_000_000)
    slot, _ = read_word(cli, bundle, flash, home, SMARTPAD_SLOT)
    marker, _ = read_word(cli, bundle, flash, home, MARKER)
    if (slot, marker) != (RECORD, 0):
        raise RuntimeError(f"hook did not survive Python exit: {slot:#x}, {marker:#x}")
    arena_word, _ = read_word(cli, bundle, flash, home, ARENA + 0xFFC)
    if arena_word != 0xA5A5A5A5:
        raise RuntimeError(f"arena changed during Python exit: {arena_word:#x}")

    reentry, trace = step(
        "smartpad", home, "down down down right right enter wait=300",
        300_000_000, "200ab000..200ab020",
    )
    if not re.search(r"N 200ab000:", trace):
        raise RuntimeError("SmartPad did not execute the native menu")
    marker, _ = read_word(cli, bundle, flash, reentry, MARKER)
    if marker != 95:
        raise RuntimeError(f"SmartPad native menu did not set marker 95: {marker:#x}")
    arena_word, _ = read_word(cli, bundle, flash, reentry, ARENA + 0xFFC)
    if arena_word != 0xA5A5A5A5:
        raise RuntimeError(f"arena changed during SmartPad visit: {arena_word:#x}")

    current = reentry
    for label, keys, function, selected, expected in (
        ("answer", "enter wait=300", "evo_app_0", 0, 42),
        ("asm", "down enter wait=300", "evo_app_1", 1, 99),
        ("sum", "down enter wait=300", "evo_app_2", 2, 42),
    ):
        address = entry[function]
        current, trace = step(
            label, current, keys, 120_000_000,
            f"{address:08x}..{address + 0x30:08x}",
        )
        if not re.search(rf"N {address:08x}:", trace):
            raise RuntimeError(f"native {function} did not run")
        actual_selected, _ = read_word(cli, bundle, flash, current, 0x2009C7B4)
        actual_result, _ = read_word(cli, bundle, flash, current, 0x2009C7B8)
        if (actual_selected, actual_result) != (selected, expected):
            raise RuntimeError(
                f"{function} result mismatch: selected {actual_selected}, result {actual_result}"
            )

    home, _ = step("leave-smartpad", current, "yequ wait=300", 120_000_000)
    listing, _ = step(
        "python-listing", home, "right right right down down enter wait=300",
        300_000_000,
    )

    second, trace = step("second-run", listing, "enter wait=500", 180_000_000,
                         "20000000..20180000")
    if not re.search(r"N 20[0-9a-f]{6}: movs r0, #191", trace):
        raise RuntimeError("second run did not report menu marker 95")
    slot, _ = read_word(cli, bundle, flash, second, SMARTPAD_SLOT)
    marker, _ = read_word(cli, bundle, flash, second, MARKER)
    if (slot, marker) != (SMARTPAD_RECORD, 0):
        raise RuntimeError(f"hook did not remove itself: {slot:#x}, {marker:#x}")
    arena_word, _ = read_word(cli, bundle, flash, second, ARENA + 0xFFC)
    if arena_word != 0:
        raise RuntimeError(f"candidate arena not cleared: {arena_word:#x}")
    print(f"verified native SmartPad menu and cleanup; evidence: {output}")


if __name__ == "__main__":
    main()
