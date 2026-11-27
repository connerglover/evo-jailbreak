"""Prepare a reproducible ARM32 overlay of pinned FlowCE/Giac sources.

The upstream worktree is never edited. This only changes known ABI assumptions
in a disposable build copy; the probe compiler reports remaining blockers.
"""

from __future__ import annotations

import sys
import pathlib
if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

import argparse
import shutil
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[2]
UPSTREAM = ROOT / ".build/flowce/release-src"
DEFAULT_OUT = ROOT / ".build/flowce/phase3"
FLOW_COMMIT = "e84a621858cbcefb2637d165f119f9157f02df24"
GIAC_COMMIT = "054c86b4c7bd6b91993e096a57b17b389b50fcb5"


def revision(path: pathlib.Path) -> str:
    return subprocess.check_output(["git", "-C", str(path), "rev-parse", "HEAD"], text=True).strip()


def replace(path: pathlib.Path, old: str, new: str, count: int = 1) -> None:
    content = path.read_text(encoding="utf-8")
    found = content.count(old)
    if found != count:
        raise RuntimeError(f"expected {count} occurrences in {path.name}, got {found}: {old[:50]!r}")
    path.write_text(content.replace(old, new), encoding="utf-8")


def prepare(out: pathlib.Path) -> pathlib.Path:
    if revision(UPSTREAM) != FLOW_COMMIT or revision(UPSTREAM / "src/giac") != GIAC_COMMIT:
        raise RuntimeError("FlowCE or Giac source revision differs from Phase 0 pin")
    for source, target in ((UPSTREAM / "src/giac", out / "giac"),
                           (UPSTREAM / "ustl", out / "ustl")):
        shutil.copytree(source, target, dirs_exist_ok=True)
    (out / "src").mkdir(parents=True, exist_ok=True)
    shutil.copy2(UPSTREAM / "src/console.h", out / "src/console.h")
    giac = out / "giac"
    ustl = out / "ustl"
    replace(giac / "config.h", "#define SIZEOF_INT 3", "#define SIZEOF_INT 4")
    replace(out / "src/console.h", "enum CONSOLE_SCREEN_SPEC{",
            "#ifdef EVO_ARM\n#undef LINE_MAX\n#endif\nenum CONSOLE_SCREEN_SPEC{")
    replace(giac / "first.h", "typedef unsigned pid_t;",
            "#ifndef EVO_ARM\ntypedef unsigned pid_t;\n#endif")
    replace(giac / "first.h", "#define _GIAC_FIRST_H_",
            "#define _GIAC_FIRST_H_\n#ifdef EVO_ARM\n#ifndef M_PI\n"
            "#define M_PI 3.14159265358979323846\n#endif\n#endif")
    replace(ustl / "config.h",
            "typedef unsigned off_t;\ntypedef unsigned size_t;\ntypedef size_t ssize_t;\ntypedef unsigned mode_t ;",
            "#ifdef EVO_ARM\n#include <sys/types.h>\n#else\n"
            "typedef unsigned off_t;\ntypedef unsigned size_t;\ntypedef size_t ssize_t;\ntypedef unsigned mode_t ;\n#endif")
    replace(ustl / "config.h", "#define SIZE_OF_INT 3", "#define SIZE_OF_INT 4")
    replace(ustl / "config.h", "#define SIZE_OF_POINTER 3", "#define SIZE_OF_POINTER 4")
    replace(ustl / "config.h", "#define SIZE_OF_SIZE_T 3", "#define SIZE_OF_SIZE_T 4")
    replace(giac / "gen.h", "#ifdef TICE\n      //dbg_printf(\"func ptr %x\\n\",(size_t) _ptr);\n"
            "      return (unary_function_eval *) (((size_t) _ptr) & 0x7fffff);",
            "#ifdef TICE\n      // Nonsecure Evo addresses need all 31 low bits; bit 31 marks quoted.\n"
            "#ifdef EVO_ARM\n      return (unary_function_eval *) (_ptr & 0x7fffffffu);\n#else\n"
            "      return (unary_function_eval *) (_ptr & 0x7fffffu);\n#endif")
    replace(giac / "gen.h", "#if defined(TICE) && !defined(HOSTGIAC) // (24-bit pointers only)",
            "#if defined(TICE) && !defined(HOSTGIAC) && !defined(EVO_ARM) // (24-bit pointers only)")
    replace(giac / "gen.h", "#if defined(TICE) && !defined(HOSTGIAC)\n      return u && *this==*u;",
            "#if defined(TICE) && !defined(HOSTGIAC) && !defined(EVO_ARM)\n      return u && *this==*u;")
    for literal in ("((ulonglong)(_ptr) & 0x7fffff )", "((ulonglong)( u._ptr) & 0x7fffff )",
                    "((ulonglong)(u->_ptr) & 0x7fffff )",
                    "((ulonglong)(u->_ptr) & 0x7fffff)"):
        # The explicit 24-bit comparison is a CE optimization. Replace only
        # the active expressions; comments remain as a useful audit trail.
        count = (giac / "gen.h").read_text().count(literal)
        if count:
            replace(giac / "gen.h", literal,
                    literal.replace("0x7fffff", "GIAC_EVO_FUNC_MASK"), count)
    gen = giac / "gen.h"
    text = gen.read_text()
    text = "#ifdef EVO_ARM\n#define GIAC_EVO_FUNC_MASK 0x7fffffffu\n#else\n#define GIAC_EVO_FUNC_MASK 0x7fffffu\n#endif\n" + text
    gen.write_text(text)
    replace(giac / "kunary.cc", "((size_t) _ptr) & 0x800000", "((size_t) _ptr) & GIAC_EVO_FUNC_QUOTED")
    replace(giac / "kglobal.cc", "res._FUNC_ |= 0x800000;", "res._FUNC_ |= GIAC_EVO_FUNC_QUOTED;")
    replace(giac / "kglobal.cc",
            "         kb_Data[6]==64 || (*(volatile unsigned char *)0xF00020 & 1) || (control_c_hook && control_c_hook())){",
            "#ifdef EVO_ARM\n"
            "         (control_c_hook && control_c_hook())){\n"
            "#else\n"
            "         kb_Data[6]==64 || (*(volatile unsigned char *)0xF00020 & 1) || (control_c_hook && control_c_hook())){\n"
            "#endif")
    replace(giac / "kidentificateur.cc", "strdup(ptr->s)",
            "giac_evo_strdup(ptr->s)")
    replace(giac / "kidentificateur.cc", '#include "giacPCH.h"',
            '#include "giacPCH.h"\n#ifdef EVO_ARM\n'
            'static char *giac_evo_strdup(const char *s) {\n'
            '    size_t n = strlen(s) + 1;\n'
            '    char *p = (char *)malloc(n);\n'
            '    if (p) memcpy(p, s, n);\n'
            '    return p;\n}\n#endif')
    gen.write_text("#ifdef EVO_ARM\n#define GIAC_EVO_FUNC_QUOTED 0x80000000u\n"
                   "#else\n#define GIAC_EVO_FUNC_QUOTED 0x800000u\n#endif\n" + gen.read_text())
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=pathlib.Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    print(prepare(args.output.resolve()))


if __name__ == "__main__":
    main()
