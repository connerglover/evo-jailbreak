"""Cross-compile selected pinned FlowCE UI units for the Evo ARM target.

This is a dependency audit. Passing objects are not a linked or running app.
"""

from __future__ import annotations

import pathlib
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

import argparse
import json
import os
import shutil
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEMO = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(DEMO))
from probe_phase3 import CXX, OUT, UPSTREAM
sys.path.insert(0, str(DEMO))
from prepare_phase3 import prepare
from prepare_phase3 import replace

DEFAULT = "answer,focus,focus_edit"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--units", default=DEFAULT,
                        help=f"comma-separated src/*.cc stems (default {DEFAULT})")
    parser.add_argument("--all", action="store_true", help="audit every top-level C++ unit")
    args = parser.parse_args()
    names = ([source.stem for source in sorted((UPSTREAM / "src").glob("*.cc"))]
             if args.all else [part.strip() for part in args.units.split(",") if part.strip()])
    if not names or len(names) != len(set(names)):
        parser.error("provide distinct source stems")
    output = ROOT / ".build/flowce/upstream-ui"
    output.mkdir(parents=True, exist_ok=True)
    prepare(OUT)
    # Quoted headers resolve beside the translation unit before -I paths. Keep
    # the pinned tree untouched and compile from the disposable ARM overlay.
    for source in (UPSTREAM / "src").iterdir():
        if source.is_file() and source.suffix in (".cc", ".h") and source.name != "console.h":
            shutil.copy2(source, OUT / "src" / source.name)
    focus = OUT / "src/focus.cc"
    focus.write_text('extern "C" unsigned evo4_ticks_32768(void);\n' +
                     focus.read_text(encoding="utf-8"), encoding="utf-8")
    replace(focus, "(clock)()", "evo4_ticks_32768()", 2)
    replace(focus, "#include <sys/power.h>\n#include <sys/lcd.h>             // (KhiCAS + Flow's thumbnails: the palette)\n#include <sys/rtc.h>",
            "#ifdef EVO_ARM\n"
            'extern "C" int evo_rtc_minutes();\n'
            'extern "C" int evo_rtc_hours();\n'
            'extern "C" int evo_battery_level();\n'
            "#else\n"
            "#include <sys/power.h>\n#include <sys/lcd.h>             // (KhiCAS + Flow's thumbnails: the palette)\n#include <sys/rtc.h>\n"
            "#endif")
    replace(focus, "rtc_Minutes", "evo_rtc_minutes()", 2)
    replace(focus, "rtc_Hours", "evo_rtc_hours()")
    replace(focus, "boot_GetBatteryStatus()", "evo_battery_level()")
    if os.environ.get("EVO_MAIN_ON_TRIAL") == "1":
        focus.write_text('extern "C" void evo_on_reset(void);\n'
                         'extern "C" int evo_on_take(void);\n' +
                         focus.read_text(encoding="utf-8"), encoding="utf-8")
        replace(focus, "void focus_busy(int on) {",
                "void focus_busy(int on) {\n  if (on) evo_on_reset();")
        replace(focus, "bool focus_busy_tick() {",
                "bool focus_busy_tick() {\n  if (evo_on_take()) return true;")
    focus.write_text('extern "C" int evo_get_angle_mode(void);\n' +
                     focus.read_text(encoding="utf-8"), encoding="utf-8")
    replace(focus,
            '} else strcpy(buf, os_get_angle_unit() ? "RAD    EXACT" : "DEG    EXACT");',
            '#ifdef EVO_ARM\n'
            '  } else strcpy(buf, evo_get_angle_mode() == 2 ? "GRD    EXACT" :\n'
            '                     evo_get_angle_mode() == 1 ? "DEG    EXACT" : "RAD    EXACT");\n'
            '#else\n'
            '  } else strcpy(buf, os_get_angle_unit() ? "RAD    EXACT" : "DEG    EXACT");\n'
            '#endif')
    replace(focus, 'ui_text_width(&ui_tb9, "FlowCE", -1)',
            'ui_text_width(&ui_tb9, "FlowEVO", -1)')
    replace(focus, 'ui_text(&ui_tb9, "CE", x, 12, UC_HEADINK, UC_HEAD, 0)',
            'ui_text(&ui_tb9, "EVO", x, 12, UC_HEADINK, UC_HEAD, 0)')
    graph = OUT / "src/focus_graph.cc"
    replace(graph,
            'static NOINL void kb_scan() {\n  volatile unsigned char * const m = (volatile unsigned char *)0xF50000;\n  __asm__ volatile("di");\n  const unsigned char m0 = *m & 3;\n  *m = 2;\n  while (*m & 3) ;\n  *m = m0;\n  __asm__ volatile("ei");\n}\nstatic inline unsigned kb_row(int g) { return ((volatile unsigned short *)0xF50010)[g]; }',
            'extern "C" void evo_keyboard_scan();\n'
            'extern "C" unsigned evo_keyboard_row(int group);\n'
            'static NOINL void kb_scan() { evo_keyboard_scan(); }\n'
            'static inline unsigned kb_row(int g) { return evo_keyboard_row(g); }')
    splash = OUT / "src/focus_menu.cc"
    splash.write_text('extern "C" unsigned evo4_ticks_32768(void);\n' +
                      splash.read_text(encoding="utf-8"), encoding="utf-8")
    replace(splash, "(clock)()", "evo4_ticks_32768()", 8)
    splash.write_text('extern "C" int evo_heap_free_bytes(void);\n' +
                      splash.read_text(encoding="utf-8"), encoding="utf-8")
    replace(splash, "(int)(size_t)malloc(0xffffff)", "evo_heap_free_bytes()")
    replace(splash, "int skip = animated && first != 2, drawn = 0, t = 0;",
            "#ifdef EVO_MAIN_FAST_SPLASH\n"
            "  int skip = 1, drawn = 0, t = 0;\n"
            "#else\n"
            "  int skip = animated && first != 2, drawn = 0, t = 0;\n"
            "#endif")
    replace(splash,
            "for (int t = 0; t < T;) {\n"
            "    t = (int)(((long)evo4_ticks_32768() - t0) * 1000 / 32768);",
            "for (int t = 0; t < T;) {\n"
            "#ifdef EVO_MAIN_FAST_SPLASH\n"
            "    t = T;\n"
            "#else\n"
            "    t = (int)(((long)evo4_ticks_32768() - t0) * 1000 / 32768);\n"
            "#endif")
    replace(splash,
            "for (bool last = false; !last;) {\n"
            "    int t = (int)(((long)evo4_ticks_32768() - t0) * 1000 / 32768);",
            "for (bool last = false; !last;) {\n"
            "#ifdef EVO_MAIN_FAST_SPLASH\n"
            "    int t = T;\n"
            "#else\n"
            "    int t = (int)(((long)evo4_ticks_32768() - t0) * 1000 / 32768);\n"
            "#endif")
    replace(splash,
            'static const char * const cr[] = {"by Tommy Bell, based on KhiCAS by Bernard Parisse",\n'
            '                                    "version " FLOWCE_VERSION " \\xc2\\xb7 free software, GNU GPL v3"};',
            'static const char * const cr[] = {"FlowCE by Tommy Bell; KhiCAS by Bernard Parisse",\n'
            '                                    "FlowEVO port by Codex, supervised by Conner Glover",\n'
            '                                    "based on v" FLOWCE_VERSION " \\xc2\\xb7 free software, GNU GPL v3"};')
    replace(splash, "for (int k = 0; k < 2; ++k)\n    ui_draw_text(&ui_tr10, cr[k]",
            "for (int k = 0; k < 3; ++k)\n    ui_draw_text(&ui_tr10, cr[k]")
    replace(splash, "UI_H - 24 + 16 * k", "UI_H - 40 + 16 * k")
    replace(splash, 'static const char name[] = "FlowCE";',
            'static const char name[] = "FlowEVO";')
    replace(splash, "enum { NL = 6 };", "enum { NL = 7 };")
    replace(splash, "{UC_INK, UC_INK, UC_INK, UC_INK, UC_ACC, UC_ACC};",
            "{UC_INK, UC_INK, UC_INK, UC_INK, UC_ACC, UC_ACC, UC_ACC};")
    replace(splash, 'const char * tag = "calculus on your TI-84 Plus CE";',
            'const char * tag = "calculus on your TI-84 Evo";')
    stats = OUT / "src/focus_stats.cc"
    # The pinned Tests branch passes NULL to focus_bar_tabs(), whose five
    # label reads fault on ARM. Repaint the already prepared probability tabs.
    replace(stats, "focus_bar_tabs(0, -1); paint_prob(); // (the card over a repainted view)",
            "ptabs(); paint_prob(); // (the card over a repainted view)")
    replace(OUT / "src/textGUI.cc", '#include "textGUI.h"',
            '#include "textGUI.h"\n#ifdef EVO_ARM\n#include <strings.h>\n#endif')
    console = OUT / "src/console.cc"
    replace(console, "#include <ti/sprintf.h>",
            "#ifdef EVO_ARM\n#define boot_sprintf sprintf\n"
            'extern "C" unsigned char *evo_ui_indexed_framebuffer();\n'
            "#else\n#include <ti/sprintf.h>\n#endif")
    replace(console, "#include <sys/lcd.h>",
            "#ifndef EVO_ARM\n#include <sys/lcd.h>\n#endif")
    replace(console, "lcd_Ram", "evo_ui_indexed_framebuffer()", 7)
    replace(OUT / "src/main.cc", "#include <ti/info.h>",
            "#ifndef EVO_ARM\n#include <ti/info.h>\n#endif")
    main = OUT / "src/main.cc"
    replace(main, "#define KHICAS_STACK 1", "#define KHICAS_STACK 0 // Evo stack belongs to the guest launcher")
    replace(main, "  angle_radian(os_get_angle_unit(),contextptr);",
            "#ifdef EVO_ARM\n  angle_mode(evo_get_angle_mode(),contextptr);\n"
            "#else\n  angle_radian(os_get_angle_unit(),contextptr);\n#endif")
    replace(main, "static void stack_reserve(){",
            "#ifndef EVO_ARM\nstatic void stack_reserve(){")
    replace(main, "static void stack_floor(){",
            "#else\nextern \"C\" void evo_flowce_stack_bounds(size_t bottom, size_t top) {\n"
            "  stack_bottom=bottom; flowce_stack_top=top;\n}\n#endif\n"
            "static void stack_floor(){")
    replace(main, "#ifdef TICE\n// The installer's appvars",
            "#if defined(TICE) && !defined(EVO_ARM)\n// The installer's appvars")
    replace(main, "void ti_sprint_float(char * ch,float d){",
            "#ifdef FAKE_GIAC\nvoid ti_sprint_float(char * ch,float d){")
    replace(main, "void do_run(const char * s){",
            "#endif // FAKE_GIAC: CE floating-point diagnostic only\n"
            "void do_run(const char * s){")
    replace(main, "int res=os_CreateEquation(buf,(equ_t *)&v.front());",
            "int res=evo_equation_write(buf,&v.front(),v.size());")
    replace(main, "int res = os_CreateEquation(equation_buf,(equ_t *)&v.front());",
            "int res = evo_equation_write(equation_buf,&v.front(),v.size());")
    replace(main, "  lcd_Control = 0b100100101101; // TI-OS default\n  exit(1);",
            "#ifdef EVO_ARM\n  evo_flowce_stop(s);\n#else\n"
            "  lcd_Control = 0b100100101101; // TI-OS default\n  exit(1);\n#endif")
    replace(main, "int main(){", "#ifndef EVO_ARM\nint main(){")
    replace(main, '"FlowCE"', '"FlowEVO"', 2)
    replace(main, "void console_output(const char * s,int l){",
            "#endif // !EVO_ARM CE startup\n"
            "void console_output(const char * s,int l){")
    replace(main, '#include "main.h"',
            '#include "main.h"\n#ifdef EVO_ARM\n'
            'extern "C" int evo_get_angle_mode(void);\n'
            'extern "C" int evo_equation_write(const char *, const unsigned char *, unsigned);\n'
            'extern "C" void evo_flowce_stop(const char *) __attribute__((noreturn));\n#endif')
    file = OUT / "src/file.cc"
    replace(file, '#include "main.h"',
            '#include "main.h"\n#ifdef EVO_ARM\n'
            'extern "C" int evo_equation_read(const char *, const unsigned char **, int *);\n'
            'typedef double real_t;\n'
            'static inline double os_RealToFloat(const real_t *x) { return *x; }\n'
            'static inline real_t os_Int24ToReal(int x) { return x; }\n'
            'static inline real_t os_FloatToReal(double x) { return x; }\n'
            'static inline real_t os_RealSub(const real_t *a, const real_t *b) { return *a-*b; }\n'
            'static inline real_t os_RealMul(const real_t *a, const real_t *b) { return (*a) * (*b); }\n'
            'static inline real_t os_RealInv(const real_t *x) { return 1.0 / *x; }\n'
            'extern "C" int evo_matrix_dims(const char *, int *, int *);\n'
            'extern "C" int evo_matrix_element(const char *, int, int, real_t *);\n'
            '#define os_GetMatrixDims evo_matrix_dims\n'
            '#define os_GetMatrixElement evo_matrix_element\n'
            '#define OS_VAR_MAT_A "A"\n#define OS_VAR_MAT_B "B"\n'
            '#define OS_VAR_MAT_C "C"\n#define OS_VAR_MAT_D "D"\n'
            '#define OS_VAR_MAT_E "E"\n#define OS_VAR_MAT_F "F"\n'
            '#define OS_VAR_MAT_G "G"\n#define OS_VAR_MAT_H "H"\n'
            '#define OS_VAR_MAT_I "I"\n#define OS_VAR_MAT_J "J"\n'
            '#endif')
    replace(file, "    const equ_t * eqptr=os_GetEquationData(varname,nullptr);",
            "#ifdef EVO_ARM\n"
            "    if (!evo_equation_read(varname,&ptr,&len)) return \"\";\n"
            "#else\n"
            "    const equ_t * eqptr=os_GetEquationData(varname,nullptr);")
    replace(file, "    len=eqptr->len;",
            "    len=eqptr->len;\n#endif")
    # The CE implementation reads the sign bit from real_t's first byte.
    # This overlay uses IEEE binary64 instead, whose sign is in the last byte.
    # Keep the pinned CE path for non-ARM builds and rationalize the absolute
    # value before restoring the sign on Evo.
    replace(file, "bool dfc2s(real_t x,double eps,char * buf){",
            "#ifdef EVO_ARM\n"
            "bool dfc2s(real_t x,double eps,char * buf){\n"
            "  const bool negative=x<0;\n"
            "  int numerator,denominator;\n"
            "  if (!dfc2f(negative?-x:x,eps,numerator,denominator)) return false;\n"
            "  sprintf(buf,negative?\"-%d/%d\":\"%d/%d\",numerator,denominator);\n"
            "  return true;\n"
            "}\n"
            "#else\n"
            "bool dfc2s(real_t x,double eps,char * buf){")
    replace(file, "// ti/vars.h", "#endif // EVO_ARM real_t bridge\n// ti/vars.h")
    about = OUT / "src/menufr.cc"
    replace(about,
            'const char apropos_string[]="FlowCE " FLOWCE_VERSION " (2026): computer algebra for the TI-84 Plus CE, made for calculus, with step-by-step solutions. By Tommy Bell.',
            'const char apropos_string[]="FlowEVO " FLOWCE_VERSION " (2026): TI-84 Evo port of Tommy Bell\'s FlowCE, written by Codex under the supervision of Conner Glover. Computer algebra for calculus, with step-by-step solutions.')
    replace(about, 'License:\\nFlowCE is free software',
            'License:\\nFlowEVO is free software')
    for stem in ("ui_gfx", "ui_font", "ui_fontdata", "ui_font_ti"):
        shutil.copy2(UPSTREAM / "src" / f"{stem}.c", OUT / "src" / f"{stem}.c")
    gfx = OUT / "src/ui_gfx.c"
    gfx.write_text('extern unsigned evo4_ticks_32768(void);\n' +
                   gfx.read_text(encoding="utf-8"), encoding="utf-8")
    replace(gfx, "clock()", "evo4_ticks_32768()", 2)
    replace(gfx, "#ifdef TICE", "#if defined(TICE) && !defined(EVO_ARM)", 2)
    replace(gfx, "static unsigned char host_fb[UI_W * UI_H];",
            "// Emulator trial RAM; not an OS-reserved address. The heap starts after it.\n"
            "#ifdef EVO_MAIN_PIC_OWNED_WORK_TRIAL\n"
            "static unsigned char *host_fb;\n"
            "#elif defined(EVO_ARM)\n"
            "#define host_fb ((unsigned char *)0x200b2000u)\n"
            "#else\nstatic unsigned char host_fb[UI_W * UI_H];\n#endif")
    replace(gfx, "unsigned char * ui_fb = FB;",
            "#ifdef EVO_MAIN_PIC_OWNED_WORK_TRIAL\n"
            "unsigned char * ui_fb;\n"
            "void evo_ui_set_owned_framebuffer(unsigned char *fb) {\n"
            "  host_fb = fb; ui_fb = fb;\n"
            "}\n"
            "#else\nunsigned char * ui_fb = FB;\n#endif")
    replace(OUT / "src/ui_font.c", "#ifdef TICE",
            "#if defined(TICE) && !defined(EVO_ARM)", 2)
    report = []
    for name in names:
        source = OUT / "src" / f"{name}.cc"
        if not source.is_file():
            parser.error(f"missing pinned FlowCE source: {source}")
        obj = output / f"{name}.o"
        command = [CXX[0], "-I", str(OUT), "-I", str(DEMO), *CXX[1:],
                   "-D_POSIX_C_SOURCE=200809L", "-DM_PI=3.14159265358979323846",
                   "-DFLOWCE_PYTHON=0", "-c",
                   str(source), "-o", str(obj)]
        run = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        log = output / f"{name}.log"
        log.write_text(run.stdout + run.stderr, encoding="utf-8")
        errors = [line.strip() for line in run.stderr.splitlines()
                  if "error:" in line or "fatal error:" in line]
        report.append({"unit": name, "ok": run.returncode == 0,
                       "object_bytes": obj.stat().st_size if run.returncode == 0 else 0,
                       "first_error": errors[0] if errors else "", "log": str(log)})
        print(f"{'PASS' if run.returncode == 0 else 'FAIL'} {name}: "
              f"{errors[0] if errors else ''}", flush=True)
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n",
                                        encoding="utf-8")
    if not all(item["ok"] for item in report):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
