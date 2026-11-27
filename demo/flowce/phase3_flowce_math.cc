// Emulator integration of FlowCE's pinned 2D math layout and renderer.
#include <string.h>
#include "mathinput.h"
#include "ui_math.h"
#include "ui_gfx.h"
#include "ui_fontdata.h"

extern "C" void evo_flowce_present(void);
#ifdef EVO_MAIN_DISPLAY
extern "C" void evo_flowce_display_init(void);
extern "C" void os_fill_rect(int, int, int, int, int);
extern "C" int os_draw_string_medium(int, int, int, int, const char *, int);
extern "C" void sync_screen(void);
#endif

extern "C" volatile unsigned evo_math_draws;
extern "C" volatile unsigned evo_math_fraction_bars;
volatile unsigned evo_math_draws;
volatile unsigned evo_math_fraction_bars;

static void label(const char *text, int x, int baseline, int color, int bg) {
    ui_draw_text(&ui_tr12, text, -1, x, baseline,
                 ui_ramp(0, color, bg), 0);
}

static void expression(const char *text, int x, int baseline, int max_width,
                       int max_height, int flags, int caret) {
    mi_layout layout;
    const int length = (int)strlen(text);
    const int level = ui_math_fit(text, length, caret, 4, max_width,
                                  max_height, flags, layout);
    for (unsigned i = 0; i < layout.ops.size(); ++i)
        if (layout.ops[i].code == MI_HLINE) ++evo_math_fraction_bars;
    ui_math_draw(layout, text, level, x, baseline, 0, UC_INK, UC_CARD, UC_ACC);
    if (caret >= 0) ui_math_caret(layout, x, baseline, 0, UC_ACC);
}

extern "C" void evo_flowce_math_draw(const char *input, const char *answer,
                                      unsigned status, int caret) {
#ifdef EVO_MAIN_DISPLAY
    evo_flowce_display_init();
#endif
    ui_noclip();
    ui_fill(0, 0, UI_W, UI_H, ui_col(0, UC_BG));
    ui_fill(0, 0, UI_W, 32, ui_col(0, UC_HEAD));
    label("FlowEVO", 9, 21, UC_HEADINK, UC_HEAD);
    ui_rrect(0, 8, 42, 304, 68, 5, UC_CARD, UC_BG);
    label("EXPRESSION", 18, 62, UC_SUB, UC_CARD);
    ui_rrect(0, 8, 116, 304, 84, 5, UC_CARD, UC_BG);
    label("ANSWER", 18, 137, UC_SUB, UC_CARD);
    evo_math_fraction_bars = 0;
    expression(input, 18, 90, 286, 36, MI_F_CALLBOX | MI_F_HINTS, caret);
    if (*answer) expression(answer, 18, 173, 286, 47,
                            MI_F_IMPLDOT | MI_F_TIDY, -1);
    label(status == 1 ? "GIAC READY" : "TYPE AN EXPRESSION",
          10, 225, UC_SUB, UC_BG);
    ++evo_math_draws;
#ifdef EVO_MAIN_DISPLAY
    os_fill_rect(300, 219, 12, 12, 0x001f);
    os_draw_string_medium(260, -14, 0xffff, 0x001f, "EVO", 0);
    sync_screen();
#else
    evo_flowce_present();
#endif
}
