"""Check Phase 6 archive retention, reinstallation, and reset after fresh guest boot."""

from __future__ import annotations

import json
import pathlib
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)  # Avoid local inspect.py shadowing the standard library.

from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from validate_phase5 import BUNDLE, EMU, ROOT, checked
from validate_phase6 import BUILD, main as validate_themes, rgb555_to_screen


def main() -> None:
    run = validate_themes()
    out: pathlib.Path = run["out"]
    flash: pathlib.Path = run["flash"]
    cli: str = run["cli"]
    symbol = run["symbol"]
    word = run["word"]
    before = run["code_base"]
    night = out / "theme-1.state"
    if (word(night, symbol("phase6_theme_index")) != 1 or
            word(night, 0x200a75e0) != 0x2009c7a0):
        raise RuntimeError("Night theme was not installed before fresh boot")

    cold = out / "cold.state"
    report = checked([cli, "run", str(BUNDLE), "--flash-file", str(flash),
                      "--max-cycles", "450000000", "--save-state", str(cold),
                      "--screenshot", str(out / "cold.png")], ROOT)
    (out / "cold.txt").write_text(report, encoding="utf-8")
    if ("stop: cycle-limit" not in report or "resets: 0" not in report or
            word(cold, 0x200a75e0) != 0x00674390):
        raise RuntimeError("fresh guest boot did not restore the SmartPad slot")

    directory = out / "cold-directory.cbor"
    checked([cli, "run", str(BUNDLE), "--flash-file", str(flash),
             "--usb-get", "hh01/inf/res?name=directory&gotohome=1",
             "--usb-out", str(directory)], ROOT)
    listing = directory.read_bytes()
    if not all(name in listing for name in (b"EV2DATA", b"EV2CODE")):
        raise RuntimeError("Phase 6 archive carriers did not survive fresh boot")

    # A Python installer may be RAM-resident, so transfer it again through
    # the guest USB route before exercising a second native install.
    sender = EMU / "target/release/evo-jailbreak.exe"
    sent = out / "cold-loader-sent.state"
    checked([str(sender), str(BUNDLE), str(flash), str(BUILD / "EV2LOAD.py"),
             "EV2LOAD", str(sent)], ROOT)
    code = (BUILD / "sample.text").read_bytes()
    raw = flash.read_bytes()
    found = [at - 16 for at in range(16, len(raw))
             if at % 4 == 0 and raw.startswith(code, at)]
    if len(found) != 1:
        raise RuntimeError(f"expected one aligned Phase 6 code copy, found {found}")
    after = found[0]

    def step(label: str, previous: pathlib.Path, keys: str, cycles: int) -> pathlib.Path:
        state = out / f"cold-{label}.state"
        result = checked([cli, "run", str(BUNDLE), "--flash-file", str(flash),
                          "--load-state", str(previous), "--keys", keys,
                          "--max-cycles", str(cycles), "--save-state", str(state),
                          "--screenshot", str(out / f"cold-{label}.png")], ROOT)
        (out / f"cold-{label}.txt").write_text(result, encoding="utf-8")
        if "stop: cycle-limit" not in result or "resets: 0" not in result:
            raise RuntimeError(f"guest failed during cold {label}: {result[-400:]}")
        return state

    python_menu = step("python-menu", sent,
                       "on wait=300 right right right down down enter wait=300", 450_000_000)
    installed = step("installed", python_menu, "enter wait=500", 250_000_000)
    if (word(installed, 0x200a75e0) != 0x2009c7a0 or
            word(installed, 0x2009c7ac) != after | 1 or
            word(installed, symbol("phase6_theme_index")) != 0 or
            word(installed, symbol("phase5_input")) != 0 or
            word(installed, symbol("phase5_history_count")) != 0):
        raise RuntimeError("fresh install did not start with Paper and empty state")
    prompt = step("quit-prompt", installed, "on wait=300", 120_000_000)
    home = step("home", prompt, "enter wait=300", 120_000_000)
    screen = step("screen", home, "down down down right right enter wait=300", 300_000_000)
    if word(screen, 0x2009c798) != 42:
        raise RuntimeError("reinstalled native callback did not draw")
    paper = json.loads((BUILD / "themes.json").read_text())["themes"][0]["rgb555"]
    with Image.open(out / "cold-screen.png") as image:
        image = image.convert("RGB")
        if (image.getpixel((1, 40)) != rgb555_to_screen(paper[0]) or
                image.getpixel((1, 1)) != rgb555_to_screen(paper[18])):
            raise RuntimeError("reinstalled screen did not use Paper colors")
    left = step("leave", screen, "yequ wait=300", 120_000_000)
    again = step("python-again", left,
                 "right right right down down enter wait=300", 300_000_000)
    cleanup = step("cleanup", again, "enter wait=500", 180_000_000)
    if (word(cleanup, 0x200a75e0) != 0x00674390 or
            word(cleanup, 0x200abffc) != 0):
        raise RuntimeError("reinstalled hook did not clean up")
    summary = {"before_code_address": f"0x{before:08x}",
               "after_code_address": f"0x{after:08x}",
               "night_hook_before_boot": True, "cold_boot_slot_original": True,
               "archive_carriers_retained": True, "reinstalled": True,
               "theme_reset_to_paper": True, "input_and_history_cleared": True,
               "cleanup": True, "physical_long_off": "pending",
               "evidence_dir": str(out)}
    (out / "phase7-coldboot-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
