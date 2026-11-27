"""Exercise all nine pinned FlowCE themes through the Evo guest SmartPad path."""

from __future__ import annotations

import hashlib
import json
import pathlib
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)  # Avoid demo/flowce/inspect.py shadowing the standard library.

from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from validate_phase5 import BUNDLE, ROOT, checked, main as validate_workflow

BUILD = ROOT / ".build/flowce/phase6"


def rgb555_to_screen(color: int) -> tuple[int, int, int]:
    r = (color >> 10) & 31
    g = (color >> 5) & 31
    b = color & 31
    g6 = (g << 1) | (g >> 4)
    return ((r << 3) | (r >> 2), (g6 << 2) | (g6 >> 4), (b << 3) | (b >> 2))


def main() -> dict:
    base = validate_workflow(ROOT / "demo/flowce/build_phase6.py", BUILD, "phase6-")
    out: pathlib.Path = base["out"]
    flash: pathlib.Path = base["flash"]
    cli: str = base["cli"]
    code_base: int = base["code_base"]
    symbol = base["symbol"]
    word = base["word"]
    themes = json.loads((BUILD / "themes.json").read_text())["themes"]
    if len(themes) != 9:
        raise RuntimeError("expected nine pinned FlowCE themes")
    state = out / "typed.state"
    samples = []
    for index in range(1, 10):
        label = f"theme-{index}"
        next_state = out / f"{label}.state"
        screenshot = out / f"{label}.png"
        command = [cli, "run", str(BUNDLE), "--flash-file", str(flash),
                   "--load-state", str(state), "--keys", "mode wait=300",
                   "--max-cycles", "120000000", "--save-state", str(next_state),
                   "--screenshot", str(screenshot), "--trace-range",
                   f"{code_base + symbol('evo_app_main'):08x}.."
                   f"{code_base + symbol('evo_app_main') + 128:08x}"]
        report = checked(command, ROOT)
        (out / f"{label}.txt").write_text(report, encoding="utf-8")
        if ("stop: cycle-limit" not in report or "resets: 0" not in report or
                f"N {code_base + symbol('evo_app_main'):08x}:" not in report):
            raise RuntimeError(f"native theme callback failed at {label}")
        expected_index = index % 9
        if (word(next_state, symbol("phase6_theme_index")) != expected_index or
                word(next_state, symbol("phase5_last_key")) != 0xe0c4 or
                word(next_state, symbol("phase5_input")) != int.from_bytes(b"X^2-", "little") or
                word(next_state, symbol("phase5_input") + 4) != ord("1") or
                word(next_state, symbol("phase5_length")) != 5):
            raise RuntimeError(f"MODE did not select theme {expected_index}")
        palette = themes[expected_index]["rgb555"]
        with Image.open(screenshot) as image:
            image = image.convert("RGB")
            observed = [image.getpixel(point) for point in
                        ((1, 40), (1, 1), (10, 80), (1, 230))]
        expected = [rgb555_to_screen(palette[slot]) for slot in (0, 18, 7, 8)]
        if observed != expected:
            raise RuntimeError(f"{themes[expected_index]['name']} pixels: "
                               f"observed {observed}, expected {expected}")
        samples.append({"theme": themes[expected_index]["name"],
                        "index": expected_index, "pixels": observed,
                        "screenshot_sha256": hashlib.sha256(screenshot.read_bytes()).hexdigest()})
        state = next_state
    if len({sample["screenshot_sha256"] for sample in samples}) != 9:
        raise RuntimeError("not all theme screens were distinct")
    summary = {"flowce_commit": json.loads((BUILD / "themes.json").read_text())[
        "flowce_commit"], "native_callback": f"0x{code_base + symbol('evo_app_main'):08x}",
        "themes": samples, "wraps_to_paper": True, "hardware": "pending",
        "scope": "theme colors on the native expression/history scaffold; no CAS or storage"}
    (out / "phase6-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({"themes_checked": [sample["theme"] for sample in samples],
                      "code_address": f"0x{code_base:08x}",
                      "hardware": "pending", "evidence_dir": str(out)}, indent=2))
    return base


if __name__ == "__main__":
    main()
