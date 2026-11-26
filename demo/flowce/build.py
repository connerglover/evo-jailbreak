"""Build a pinned, isolated FlowCE graphics routine for the Evo native loader.

This is a compatibility probe, not a port of the FlowCE calculator app.
The extracted GPL-3.0-or-later source stays in the ignored .build directory.
"""

from __future__ import annotations

import pathlib
import subprocess


ROOT = pathlib.Path(__file__).resolve().parents[2]
UPSTREAM = ROOT / ".build" / "FlowCE"
OUTPUT = ROOT / ".build" / "flowce"
URL = "https://github.com/tommyb3ll/FlowCE.git"
COMMIT = "68cddf63227fac3e17b571a43ff8aa2b22cc1839"


def run(*args: str, cwd: pathlib.Path = ROOT) -> str:
    result = subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True)
    return result.stdout.strip()


def ensure_source() -> pathlib.Path:
    if not (UPSTREAM / ".git").exists():
        run("git", "clone", "--depth", "1", "--filter=blob:none", URL, str(UPSTREAM))
    if run("git", "rev-parse", "HEAD", cwd=UPSTREAM) != COMMIT:
        run("git", "fetch", "--depth", "1", "origin", COMMIT, cwd=UPSTREAM)
        run("git", "checkout", "--detach", COMMIT, cwd=UPSTREAM)
    return UPSTREAM / "src" / "ui_gfx.c"


def extract_mix16(source: str) -> str:
    start = source.index("static unsigned short mix16(")
    opening = source.index("{", start)
    depth = 0
    for offset in range(opening, len(source)):
        if source[offset] == "{":
            depth += 1
        elif source[offset] == "}":
            depth -= 1
            if depth == 0:
                return source[start : offset + 1]
    raise ValueError("FlowCE mix16 function has no closing brace")


def main() -> None:
    source = ensure_source()
    original = extract_mix16(source.read_text(encoding="utf-8"))
    OUTPUT.mkdir(parents=True, exist_ok=True)
    generated = OUTPUT / "flowce_mix16.c"
    generated.write_text(
        '#include "evo_native.h"\n\n'
        + original
        + "\n\n"
        + "evo_obj_t evo_entry(void *self, uint32_t nargs, uint32_t nkw) {\n"
        + "    (void)self; (void)nargs; (void)nkw;\n"
        + "    volatile unsigned short a = 0, b = 0x7fff;\n"
        + "    volatile int t = 128;\n"
        + "    return EVO_INT(mix16(a, b, t));\n"
        + "}\n",
        encoding="utf-8",
    )
    loader = OUTPUT / "FLOWMIX.py"
    print(run("python", "tools/build.py", str(generated), "--output", str(loader)))
    print(f"FlowCE source {COMMIT}, generated {loader}")


if __name__ == "__main__":
    main()
