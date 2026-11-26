"""Verify native SmartPad event drawing, then remove the callback."""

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


RECORD = 0x2009C7AC
DRAW_MARKER = 0x2009C7A8
FRAME_PIXEL = 0x20049310
FRAME_LAST_PIXEL = 0x2004CD30
DRAW_BUFFER = 0x20073C14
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
    output = pathlib.Path(tempfile.mkdtemp(prefix="smartpad-draw-", dir=ROOT / ".build"))
    program = output / "SPTDRAW.py"
    checked([
        sys.executable, str(ROOT / "tools" / "build.py"),
        str(ROOT / "payload" / "smartpad_draw_probe.S"),
        "--output", str(program),
    ], ROOT)
    symbols = checked([
        "arm-none-eabi-nm", "--defined-only", str(output / "payload.o"),
    ], ROOT)
    offsets = {
        name: int(address, 16)
        for address, name in re.findall(r"^([0-9a-f]{8})\s+\S\s+(template|marker|record)$",
                                        symbols, re.MULTILINE)
    }
    if set(offsets) != {"template", "marker", "record"} or (
        offsets["marker"] - offsets["template"],
        offsets["record"] - offsets["template"],
    ) != (0x28, 0x2C) or len((output / "payload.bin").read_bytes()) != offsets["template"] + 64:
        raise RuntimeError(f"64-byte callback layout changed: {offsets}")
    flash = output / "calc.flash"
    sent = output / "sent.state"
    checked([cli, "provision", str(bundle), "--flash-file", str(flash)], ROOT)
    checked([sender, str(bundle), str(flash), str(program), "SPTDRAW", str(sent)], ROOT)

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
    marker, _ = read_word(cli, bundle, flash, listing, DRAW_MARKER)
    if (slot, marker) != (SMARTPAD_RECORD, 0):
        raise RuntimeError(f"unexpected initial launcher state: {slot:#x}, {marker:#x}")

    first, trace = step("first-run", listing, "enter wait=500", 180_000_000,
                        "20000000..20180000")
    if not re.search(r"N 20[0-9a-f]{6}: movs r0, #85", trace):
        raise RuntimeError("native hook installer did not return 42")
    slot, _ = read_word(cli, bundle, flash, first, SMARTPAD_SLOT)
    if slot != RECORD:
        raise RuntimeError(f"launcher record was not installed: {slot:#x}")

    prompt, _ = step("quit-prompt", first, "on wait=300", 120_000_000)
    home, _ = step("home", prompt, "enter wait=300", 120_000_000)
    slot, _ = read_word(cli, bundle, flash, home, SMARTPAD_SLOT)
    marker, _ = read_word(cli, bundle, flash, home, DRAW_MARKER)
    if (slot, marker) != (RECORD, 0):
        raise RuntimeError(f"hook did not survive Python exit: {slot:#x}, {marker:#x}")

    reentry, trace = step(
        "smartpad", home, "down down down right right enter wait=300",
        300_000_000, "2009c780..2009c7a0",
    )
    if not re.search(r"N 2009c780: push \{r4, lr\}", trace):
        raise RuntimeError("SmartPad did not execute the RAM drawing callback")
    marker, _ = read_word(cli, bundle, flash, reentry, DRAW_MARKER)
    if marker != 31:
        raise RuntimeError(f"SmartPad drawing callback did not finish: {marker:#x}")
    front_first, _ = read_word(cli, bundle, flash, reentry, FRAME_PIXEL)
    front_last, _ = read_word(cli, bundle, flash, reentry, FRAME_LAST_PIXEL)
    back_first, _ = read_word(cli, bundle, flash, reentry, DRAW_BUFFER)
    if (front_first, front_last, back_first) != (0xFFFF001F, 0xFFFF001F, 0x001F001F):
        raise RuntimeError(
            f"native line was not copied to LCD: {front_first:#x}, "
            f"{front_last:#x}, {back_first:#x}"
        )

    home, _ = step("leave-smartpad", reentry, "yequ wait=300", 120_000_000)
    listing, _ = step(
        "python-listing", home, "right right right down down enter wait=300",
        300_000_000,
    )

    second, trace = step("second-run", listing, "enter wait=500", 180_000_000,
                         "20000000..20180000")
    if not re.search(r"N 20[0-9a-f]{6}: movs r0, #187", trace):
        raise RuntimeError("second run did not report draw marker 93")
    slot, _ = read_word(cli, bundle, flash, second, SMARTPAD_SLOT)
    marker, _ = read_word(cli, bundle, flash, second, DRAW_MARKER)
    if (slot, marker) != (SMARTPAD_RECORD, 0):
        raise RuntimeError(f"hook did not remove itself: {slot:#x}, {marker:#x}")
    print(f"verified SmartPad native framebuffer line and callback cleanup; evidence: {output}")


if __name__ == "__main__":
    main()
