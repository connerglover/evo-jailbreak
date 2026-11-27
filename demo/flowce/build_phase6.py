"""Build the native nine-theme FlowCE workflow from pinned upstream palettes."""

from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEMO = pathlib.Path(__file__).resolve().parent
OUT = ROOT / ".build/flowce/phase6"
SOURCE = ROOT / ".build/flowce/release-src/src/ui_gfx.c"
FLOW_COMMIT = "e84a621858cbcefb2637d165f119f9157f02df24"
THEMES = (
    ("Paper", "ui_theme_paper"), ("Night", "ui_theme_night"),
    ("Sand", "T_sand"), ("Mint", "T_mint"), ("Arctic", "T_arctic"),
    ("Ember", "T_ember"), ("Rose", "T_rose"),
    ("Grape", "T_grape"), ("Forest", "T_forest"),
)


def main() -> None:
    revision = subprocess.check_output(
        ["git", "-C", str(SOURCE.parents[1]), "rev-parse", "HEAD"], text=True).strip()
    if revision != FLOW_COMMIT:
        raise RuntimeError("FlowCE source differs from the Phase 0 pin")
    source = SOURCE.read_text(encoding="utf-8")
    names = re.findall(r'"([A-Za-z-]+)"', source[source.index(
        'const char * const ui_theme_names[UI_NTHEMES] = {"Paper"'):][:180])[:9]
    if names != [name for name, _ in THEMES]:
        raise RuntimeError(f"FlowCE theme order changed: {names}")
    data = []
    for name, identifier in THEMES:
        match = re.search(r"\b" + re.escape(identifier) + r"\s*=\s*\{\{(.*?)\}\},\s*\{",
                          source, re.S)
        if not match:
            raise RuntimeError(f"FlowCE theme not found: {identifier}")
        triples = re.findall(r"\{\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\}", match[1] + "}")
        if len(triples) != 24:
            raise RuntimeError(f"FlowCE theme has {len(triples)} slots: {name}")
        colors = []
        for triple in triples:
            r, g, b = (int(component) >> 3 for component in triple)
            colors.append((r << 10) | (g << 5) | b)
        data.append({"name": name, "rgb555": colors})
    OUT.mkdir(parents=True, exist_ok=True)
    header = OUT / "phase6_themes.h"
    records = ["    {{" + ", ".join(f"0x{v:04x}u" for v in record["rgb555"])
               + f'}}, "{record["name"].upper()}"' + "}" for record in data]
    header.write_text(
        "// Generated from pinned FlowCE ui_gfx.c; all 24 slots per theme.\n"
        "struct Phase6Theme { uint16_t color[24]; char name[8]; };\n"
        'extern "C" {\n'
        "uint32_t phase6_theme_index;\n"
        "Phase6Theme phase6_themes[9] = {\n" + ",\n".join(records)
        + "\n};\n}\n", encoding="ascii")
    template = OUT / "phase6_workflow.cc.in"
    template.write_text("#define FLOWCE_PHASE6 1\n" + (DEMO / "phase5_workflow.cc.in").read_text(
        encoding="ascii"), encoding="ascii")
    subprocess.run([sys.executable, str(DEMO / "build_phase4.py"),
                    "--output", str(OUT), "--no-sample-jump-tables",
                    "--sample-template", str(template)], cwd=ROOT, check=True)
    (OUT / "themes.json").write_text(json.dumps({"flowce_commit": revision,
                                                   "themes": data}, indent=2) + "\n")
    print(json.dumps({"themes": [record["name"] for record in data]}, indent=2))


if __name__ == "__main__":
    main()
