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
import argparse

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEMO = pathlib.Path(__file__).resolve().parent
SOURCE = ROOT / ".build/flowce/release-src/src/ui_gfx.c"
FONT_SOURCE = SOURCE.with_name("ui_fontdata.c")
OUT = ROOT / ".build/flowce/phase4"
FLOW_COMMIT = "e84a621858cbcefb2637d165f119f9157f02df24"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=pathlib.Path, default=OUT)
    parser.add_argument("--sample-template", type=pathlib.Path,
                        default=DEMO / "phase4_sample.cc.in")
    parser.add_argument("--no-sample-jump-tables", action="store_true")
    args = parser.parse_args()
    out = args.output.resolve()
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
    template = args.sample_template.resolve().read_text(encoding="ascii")
    for placeholder, value in colors.items():
        template = template.replace(placeholder, f"0x{value:04x}u")
    out.mkdir(parents=True, exist_ok=True)
    generated = out / "phase4_sample.cc"
    generated.write_text(template, encoding="ascii")
    font_text = FONT_SOURCE.read_text(encoding="ascii")
    bit_match = re.search(r"static const unsigned char ui_tr12_bits\[(\d+)\] = \{(.*?)\};",
                          font_text, re.S)
    glyph_match = re.search(r"static const ui_glyph ui_tr12_glyphs\[(\d+)\] = \{(.*?)\};",
                            font_text, re.S)
    if not bit_match or not glyph_match:
        raise RuntimeError("pinned FlowCE ui_tr12 font missing")
    bits = [int(value) for value in re.findall(r"\d+", bit_match[2])]
    glyphs = [[int(value) for value in re.findall(r"-?\d+", record)]
              for record in re.findall(r"\{([^{}]+)\}", glyph_match[2])]
    if (len(bits) != int(bit_match[1]) or len(glyphs) != int(glyph_match[1]) or
            any(len(glyph) != 7 or glyph[1] + (glyph[3] * glyph[4] + 3) // 4 > len(bits)
                for glyph in glyphs)):
        raise RuntimeError("pinned FlowCE font record count changed")
    font_source = out / "phase4_font.c"
    header = ('#include "phase4_services.h"\n'
              'typedef struct { uint8_t code; uint16_t off; uint8_t adv,w,h; '
              'int8_t ox,oy; } evo4_glyph;\n')
    bit_lines = [",".join(map(str, bits[i:i + 24])) for i in range(0, len(bits), 24)]
    glyph_lines = ["{" + ",".join(map(str, glyph)) + "}" for glyph in glyphs]
    font_source.write_text(
        header + "static const uint8_t bits[] = {\n" +
        ",\n".join(bit_lines) + "\n};\n" +
        "static const evo4_glyph glyphs[] = {\n" +
        ",\n".join(glyph_lines) + "\n};\n" +
        (DEMO / "phase4_font_impl.inc").read_text(encoding="ascii"),
        encoding="ascii")
    build_command = [sys.executable, str(DEMO / "build_phase2.py"),
                    "--output", str(out),
                    "--pic",
                    "--sample-source", str(generated),
                    "--entry-source", str(DEMO / "phase4_entry.S"),
                    "--extra-source", str(DEMO / "phase4_services.c"),
                    "--extra-source", str(font_source)]
    if args.no_sample_jump_tables:
        build_command.append("--no-sample-jump-tables")
    subprocess.run(build_command, cwd=ROOT, check=True)
    report = {"flowce_commit": revision, "source": "src/ui_gfx.c:ui_theme_paper",
              "rgb555_colors": {name: f"0x{value:04x}" for name, value in colors.items()},
              "generated_sha256": hashlib.sha256(generated.read_bytes()).hexdigest()}
    report["font"] = {"face": "ui_tr12", "source": "src/ui_fontdata.c",
                      "bits": len(bits), "glyphs": len(glyphs),
                      "generated_sha256": hashlib.sha256(font_source.read_bytes()).hexdigest()}
    (out / "palette.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
