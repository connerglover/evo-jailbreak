"""Build the Phase 4 display/input conformance image from pinned FlowCE colors."""

from __future__ import annotations

import pathlib
import sys
if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

import hashlib
import json
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEMO = pathlib.Path(__file__).resolve().parent
SOURCE = ROOT / ".build/flowce/release-src/src/ui_gfx.c"
OUT = ROOT / ".build/flowce/phase4"
FLOW_COMMIT = "e84a621858cbcefb2637d165f119f9157f02df24"


def main() -> None:
    source_root = SOURCE.parents[1]
    revision = subprocess.check_output(["git", "-C", str(source_root), "rev-parse", "HEAD"],
                                       text=True).strip()
    if revision != FLOW_COMMIT:
        raise RuntimeError("FlowCE source differs from the Phase 0 pin")
    text = SOURCE.read_text(encoding="utf-8")
    block = text[text.index("const ui_theme ui_theme_paper = {{"):
                 text.index("const ui_theme ui_theme_night", text.index("const ui_theme ui_theme_paper = {{"))]
    triples = re.findall(r"\{\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\}", block)
    if len(triples) < 24:
        raise RuntimeError("pinned Paper theme changed")
    colors = {}
    for placeholder, index in (("__PAPER_BG__", 0), ("__PAPER_INK__", 1),
                                ("__PAPER_ACC__", 4), ("__PAPER_CARD__", 7)):
        r, g, b = (int(component) >> 3 for component in triples[index])
        colors[placeholder] = (r << 10) | (g << 5) | b
    template = (DEMO / "phase4_sample.cc.in").read_text(encoding="ascii")
    for placeholder, value in colors.items():
        template = template.replace(placeholder, f"0x{value:04x}u")
    OUT.mkdir(parents=True, exist_ok=True)
    generated = OUT / "phase4_sample.cc"
    generated.write_text(template, encoding="ascii")
    subprocess.run([sys.executable, str(DEMO / "build_phase2.py"),
                    "--output", str(OUT),
                    "--pic",
                    "--sample-source", str(generated),
                    "--entry-source", str(DEMO / "phase4_entry.S"),
                    "--extra-source", str(DEMO / "phase4_services.c")], cwd=ROOT, check=True)
    report = {"flowce_commit": revision, "source": "src/ui_gfx.c:ui_theme_paper",
              "rgb555_colors": {name: f"0x{value:04x}" for name, value in colors.items()},
              "generated_sha256": hashlib.sha256(generated.read_bytes()).hexdigest()}
    (OUT / "palette.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
