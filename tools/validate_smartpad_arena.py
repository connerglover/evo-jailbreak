"""Verify a guarded 4 KiB SmartPad code arena across Python exit."""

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
    output = pathlib.Path(tempfile.mkdtemp(prefix="smartpad-arena-", dir=ROOT / ".build"))
    program = output / "SPARENA.py"
    checked([
        sys.executable, str(ROOT / "tools" / "build.py"),
        str(ROOT / "payload" / "smartpad_arena_probe.S"),
        "--output", str(program),
    ], ROOT)
    flash = output / "calc.flash"
    sent = output / "sent.state"
    checked([cli, "provision", str(bundle), "--flash-file", str(flash)], ROOT)
    checked([sender, str(bundle), str(flash), str(program), "SPARENA", str(sent)], ROOT)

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
    if not re.search(r"N 200ab000: movs r2, #94", trace):
        raise RuntimeError("SmartPad did not execute code in the candidate arena")
    marker, _ = read_word(cli, bundle, flash, reentry, MARKER)
    if marker != 94:
        raise RuntimeError(f"SmartPad arena callback did not set marker 94: {marker:#x}")
    arena_word, _ = read_word(cli, bundle, flash, reentry, ARENA + 0xFFC)
    if arena_word != 0xA5A5A5A5:
        raise RuntimeError(f"arena changed during SmartPad visit: {arena_word:#x}")

    home, _ = step("leave-smartpad", reentry, "yequ wait=300", 120_000_000)
    listing, _ = step(
        "python-listing", home, "right right right down down enter wait=300",
        300_000_000,
    )

    second, trace = step("second-run", listing, "enter wait=500", 180_000_000,
                         "20000000..20180000")
    if not re.search(r"N 20[0-9a-f]{6}: movs r0, #189", trace):
        raise RuntimeError("second run did not report arena marker 94")
    slot, _ = read_word(cli, bundle, flash, second, SMARTPAD_SLOT)
    marker, _ = read_word(cli, bundle, flash, second, MARKER)
    if (slot, marker) != (SMARTPAD_RECORD, 0):
        raise RuntimeError(f"hook did not remove itself: {slot:#x}, {marker:#x}")
    arena_word, _ = read_word(cli, bundle, flash, second, ARENA + 0xFFC)
    if arena_word != 0:
        raise RuntimeError(f"candidate arena not cleared: {arena_word:#x}")
    print(f"verified 4 KiB candidate arena survived Python exit and SmartPad; evidence: {output}")


if __name__ == "__main__":
    main()
