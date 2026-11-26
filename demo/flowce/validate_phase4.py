"""Exercise FlowCE Paper colors and native SmartPad key events in the Evo guest."""

from __future__ import annotations

import pathlib
import sys
if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

import hashlib
import json
import os
import re
import tempfile
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from validate_launcher_hook import check_firmware, read_word
from validate_shell import checked

BUILD = ROOT / ".build/flowce/phase4"
BUNDLE = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
EMU = ROOT.parent / "ti84evo-emu"


def main() -> None:
    check_firmware(BUNDLE)
    checked([sys.executable, str(ROOT / "demo/flowce/build_phase4.py")], ROOT)
    manifest = json.loads((BUILD / "manifest.json").read_text())
    env = os.environ.copy()
    env["CARGO_TARGET_DIR"] = str(EMU / "target")
    checked(["cargo", "build", "--release", "-p", "evo-cli"], EMU, env)
    checked(["cargo", "build", "--release", "--bin", "evo-jailbreak",
             "--bin", "send_native"], ROOT, env)
    cli = str(EMU / "target/release/evo-cli.exe")
    sender = str(EMU / "target/release/evo-jailbreak.exe")
    native_sender = str(EMU / "target/release/send_native.exe")
    out = pathlib.Path(tempfile.mkdtemp(prefix="phase4-", dir=ROOT / ".build/flowce"))
    flash = out / "calc.flash"
    checked([cli, "provision", str(BUNDLE), "--flash-file", str(flash)], ROOT)
    for name in ("EV2DATA", "EV2CODE"):
        checked([native_sender, str(BUNDLE), str(flash),
                 str(BUILD / f"{name}.8mp2"), str(out / f"{name}.state")], ROOT)
    sent = out / "sent.state"
    checked([sender, str(BUNDLE), str(flash), str(BUILD / "EV2LOAD.py"),
             "EV2LOAD", str(sent)], ROOT)
    code = (BUILD / "sample.text").read_bytes()
    saved_flash = flash.read_bytes()
    hits = []
    start = 16
    while True:
        at = saved_flash.find(code, start)
        if at < 0:
            break
        if (at - 16) % 4 == 0:
            hits.append(at - 16)
        start = at + 1
    if len(hits) != 1:
        raise RuntimeError(f"expected one aligned archived code copy: {hits}")
    code_base = hits[0]
    symbols = checked(["arm-none-eabi-nm", "-n", str(BUILD / "sample.elf")], ROOT)

    def symbol(name: str) -> int:
        match = re.search(rf"^([0-9a-f]+)\s+[A-Za-z]\s+{re.escape(name)}$", symbols, re.M)
        if not match:
            raise RuntimeError(f"missing symbol {name}")
        return int(match[1], 16)

    def step(label: str, previous: pathlib.Path, keys: str,
             cycles: int, trace: bool = False) -> tuple[pathlib.Path, str]:
        state = out / f"{label}.state"
        command = [cli, "run", str(BUNDLE), "--flash-file", str(flash),
                   "--load-state", str(previous), "--keys", keys,
                   "--max-cycles", str(cycles), "--save-state", str(state),
                   "--screenshot", str(out / f"{label}.png")]
        if trace:
            command += ["--trace-range", f"{code_base:08x}..{code_base + len(code):08x}"]
        report = checked(command, ROOT)
        (out / f"{label}.txt").write_text(report, encoding="utf-8")
        if "stop: cycle-limit" not in report or "resets: 0" not in report:
            raise RuntimeError(f"guest failed during {label}: {report[-500:]}")
        return state, report

    def word(state: pathlib.Path, address: int) -> int:
        return read_word(cli, BUNDLE, flash, state, address)[0]

    listing, _ = step("listing", sent,
                      "on wait=300 right right right down down enter wait=300", 450_000_000)
    installed, _ = step("install", listing, "enter wait=500", 250_000_000)
    if word(installed, 0x200a75e0) != 0x2009c7a0 or (
            word(installed, 0x2009c7ac) != code_base | 1):
        raise RuntimeError("archive-backed service app did not install")
    if word(installed, symbol("_ZL11constructed")) != 12 or (
            word(installed, 0x200ab000 + manifest["relocation"]["ram_offset"])
            != (code_base + manifest["relocation"]["code_offset"]) | 1):
        raise RuntimeError("constructor or relocation did not initialize")
    prompt, _ = step("quit-prompt", installed, "on wait=300", 120_000_000)
    home, _ = step("home", prompt, "enter wait=300", 120_000_000)
    screen, trace = step("screen", home,
                         "down down down right right enter wait=300", 300_000_000, True)
    if f"N {code_base:08x}:" not in trace or word(screen, 0x2009c798) != 42:
        raise RuntimeError("native display callback did not run")
    key_count_addr = symbol("phase4_key_count")
    last_key_addr = symbol("phase4_last_key")
    selection_addr = symbol("phase4_selection")
    down, trace = step("down", screen, "down wait=300", 120_000_000, True)
    if (word(down, last_key_addr), word(down, selection_addr)) != (0xe005, 1):
        raise RuntimeError("Down event code or selection changed")
    up, _ = step("up", down, "up wait=300", 120_000_000)
    if (word(up, last_key_addr), word(up, selection_addr)) != (0xe004, 0):
        raise RuntimeError("Up event code or selection changed")
    enter, _ = step("enter", up, "enter wait=300", 120_000_000)
    if word(enter, last_key_addr) != 0xe41c or word(enter, key_count_addr) < 3:
        raise RuntimeError("Enter event was not recorded")
    screens = [out / f"{name}.png" for name in ("screen", "down", "up", "enter")]
    digests = [hashlib.sha256(path.read_bytes()).hexdigest() for path in screens]
    if digests[0] == digests[1] or digests[1] == digests[2]:
        raise RuntimeError("selection screens did not redraw")
    with Image.open(screens[0]) as image:
        dimensions = image.size
        pixels = {f"{x},{y}": image.convert("RGB").getpixel((x, y))
                  for x, y in ((5, 40), (15, 20), (10, 44), (12, 190))}
    if (dimensions != (320, 240) or pixels != {
            "5,40": (247, 255, 255), "15,20": (247, 255, 255),
            "10,44": (255, 255, 255), "12,190": (33, 89, 206)}):
        raise RuntimeError(f"unexpected Paper-theme display pixels: {pixels}")
    left, _ = step("leave", enter, "yequ wait=300", 120_000_000)
    listing, _ = step("listing-again", left,
                      "right right right down down enter wait=300", 300_000_000)
    cleanup, _ = step("cleanup", listing, "enter wait=500", 180_000_000)
    if (word(cleanup, 0x200a75e0), word(cleanup, 0x200abffc)) != (0x00674390, 0):
        raise RuntimeError("service app cleanup failed")
    summary = {"code_address": f"0x{code_base:08x}", "screen": dimensions,
               "sampled_pixels": pixels, "screens_sha256": digests,
               "key_count": word(enter, key_count_addr),
               "keys": {"down": "0xe005", "up": "0xe004", "enter": "0xe41c"},
               "cleanup": True, "hardware": "pending", "evidence_dir": str(out)}
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
