"""Drive the native FlowCE expression/history scaffold through the Evo guest."""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from validate_launcher_hook import check_firmware, read_word
from validate_shell import checked

BUILD = ROOT / ".build/flowce/phase5"
BUNDLE = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
EMU = ROOT.parent / "ti84evo-emu"


def main(build_script: pathlib.Path = ROOT / "demo/flowce/build_phase5.py",
         build: pathlib.Path = BUILD, prefix: str = "phase5-") -> dict:
    check_firmware(BUNDLE)
    checked([sys.executable, str(build_script)], ROOT)
    code = (build / "sample.text").read_bytes()
    symbols = checked(["arm-none-eabi-nm", "-n", str(build / "sample.elf")], ROOT)

    def symbol(name: str) -> int:
        match = re.search(rf"^([0-9a-f]+)\s+[A-Za-z]\s+{re.escape(name)}$", symbols, re.M)
        if not match:
            raise RuntimeError(f"missing native symbol {name}")
        return int(match[1], 16)

    env = os.environ.copy()
    env["CARGO_TARGET_DIR"] = str(EMU / "target")
    checked(["cargo", "build", "--release", "-p", "evo-cli"], EMU, env)
    checked(["cargo", "build", "--release", "--bin", "evo-jailbreak",
             "--bin", "send_native"], ROOT, env)
    cli = str(EMU / "target/release/evo-cli.exe")
    sender = str(EMU / "target/release/evo-jailbreak.exe")
    native_sender = str(EMU / "target/release/send_native.exe")
    out = pathlib.Path(tempfile.mkdtemp(prefix=prefix, dir=ROOT / ".build/flowce"))
    flash = out / "calc.flash"
    checked([cli, "provision", str(BUNDLE), "--flash-file", str(flash)], ROOT)
    for name in ("EV2DATA", "EV2CODE"):
        checked([native_sender, str(BUNDLE), str(flash),
                 str(build / f"{name}.8mp2"), str(out / f"{name}.state")], ROOT)
    sent = out / "sent.state"
    checked([sender, str(BUNDLE), str(flash), str(build / "EV2LOAD.py"),
             "EV2LOAD", str(sent)], ROOT)
    raw_flash = flash.read_bytes()
    found = [at - 16 for at in range(16, len(raw_flash))
             if at % 4 == 0 and raw_flash.startswith(code, at)]
    if len(found) != 1:
        raise RuntimeError(f"expected one aligned native image, found {found}")
    code_base = found[0]

    def step(label: str, previous: pathlib.Path, keys: str,
             cycles: int, trace: bool = False) -> pathlib.Path:
        state = out / f"{label}.state"
        command = [cli, "run", str(BUNDLE), "--flash-file", str(flash),
                   "--load-state", str(previous), "--keys", keys,
                   "--max-cycles", str(cycles), "--save-state", str(state),
                   "--screenshot", str(out / f"{label}.png")]
        if trace:
            command += ["--trace-range",
                        f"{code_base + symbol('_ZL6insertc'):08x}.."
                        f"{code_base + symbol('evo_app_main') + 128:08x}"]
        report = checked(command, ROOT)
        (out / f"{label}.txt").write_text(report, encoding="utf-8")
        if "stop: cycle-limit" not in report or "resets: 0" not in report:
            raise RuntimeError(f"guest failed during {label}: {report[-400:]}")
        if trace and (f"N {code_base + symbol('evo_app_main'):08x}:" not in report or
                      f"N {code_base + symbol('_ZL6insertc'):08x}:" not in report):
            raise RuntimeError("native expression callback and insertion were not traced")
        return state

    def word(state: pathlib.Path, address: int) -> int:
        return read_word(cli, BUNDLE, flash, state, address)[0]

    def text_at(state: pathlib.Path, address: int, size: int = 32) -> str:
        raw = b"".join(word(state, address + offset).to_bytes(4, "little")
                       for offset in range(0, size, 4))
        return raw.split(b"\0", 1)[0].decode("ascii")

    listing = step("listing", sent,
                   "on wait=300 right right right down down enter wait=300", 450_000_000)
    installed = step("install", listing, "enter wait=500", 250_000_000)
    if (word(installed, 0x200a75e0), word(installed, 0x2009c7ac)) != (
            0x2009c7a0, code_base | 1):
        raise RuntimeError("native workflow did not install")
    if word(installed, symbol("_ZL11constructed")) != 12:
        raise RuntimeError("C++ constructor did not run")
    prompt = step("quit-prompt", installed, "on wait=300", 120_000_000)
    home = step("home", prompt, "enter wait=300", 120_000_000)
    screen = step("screen", home,
                  "down down down right right enter wait=300", 300_000_000)
    if word(screen, 0x2009c798) != 42:
        raise RuntimeError("native workflow did not draw")
    typed = step("typed", screen, "xton square sub 1 wait=300", 180_000_000, True)
    input_addr = symbol("phase5_input")
    history_addr = symbol("phase5_history")
    if (text_at(typed, input_addr) != "X^2-1" or
            (word(typed, symbol("phase5_length")),
             word(typed, symbol("phase5_cursor"))) != (5, 5)):
        raise RuntimeError("symbolic expression entry failed")
    edited = step("edited", typed, "left del wait=300", 120_000_000)
    if (text_at(edited, input_addr) != "X^21" or
            word(edited, symbol("phase5_cursor")) != 3):
        raise RuntimeError("cursor edit failed")
    submitted = step("submitted", typed, "enter wait=300", 120_000_000)
    if (text_at(submitted, history_addr) != "X^2-1" or
            word(submitted, symbol("phase5_history_count")) != 1 or
            word(submitted, symbol("phase5_evaluation_requests")) != 1 or
            word(submitted, symbol("phase5_status")) != 1 or
            text_at(submitted, input_addr)):
        raise RuntimeError("history/evaluation-request flow failed")
    recalled = step("recalled", submitted, "up wait=300", 120_000_000)
    if text_at(recalled, input_addr) != "X^2-1":
        raise RuntimeError("history recall failed")
    blank = step("blank", submitted, "enter wait=300", 120_000_000)
    if word(blank, symbol("phase5_status")) != 3 or (
            word(blank, symbol("phase5_evaluation_requests")) != 1):
        raise RuntimeError("empty-input handling failed")
    on = step("on", recalled, "on wait=300", 120_000_000)
    if word(on, symbol("phase5_status")) != 4:
        raise RuntimeError("ON cancellation status failed")
    if (hashlib.sha256((out / "screen.png").read_bytes()).digest() ==
            hashlib.sha256((out / "typed.png").read_bytes()).digest() or
            hashlib.sha256((out / "typed.png").read_bytes()).digest() ==
            hashlib.sha256((out / "submitted.png").read_bytes()).digest()):
        raise RuntimeError("expression/history screen did not redraw")
    left = step("leave", recalled, "yequ wait=300", 120_000_000)
    again = step("listing-again", left,
                 "right right right down down enter wait=300", 300_000_000)
    cleanup = step("cleanup", again, "enter wait=500", 180_000_000)
    if (word(cleanup, 0x200a75e0), word(cleanup, 0x200abffc)) != (0x00674390, 0):
        raise RuntimeError("workflow cleanup failed")
    summary = {"code_address": f"0x{code_base:08x}", "entered": "X^2-1",
               "native_insert_address": f"0x{code_base + symbol('_ZL6insertc'):08x}",
               "native_callback_address": f"0x{code_base + symbol('evo_app_main'):08x}",
               "history_entries": 1, "evaluation_requests": 1,
               "evaluation_result": "GIAC NOT LINKED", "cursor_edit": "X^21",
               "recall": True, "empty_input": True, "on_status": True,
               "cleanup": True, "hardware": "pending", "evidence_dir": str(out)}
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    return {"out": out, "flash": flash, "code_base": code_base,
            "cli": cli, "symbol": symbol, "word": word}


if __name__ == "__main__":
    main()
