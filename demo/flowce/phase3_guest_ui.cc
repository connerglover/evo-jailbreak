// Emulator-only calculator input loop for the native Giac evaluator.
// This is an integration probe, not the upstream FlowCE editor.
#include <stdint.h>
#include <string.h>
#include "phase4_services.h"

extern "C" int evo_giac_eval(const char *, char *, unsigned);
#ifdef EVO_FLOWCE_SPLASH
extern "C" void evo_flowce_present(void);
#endif
#ifdef EVO_FLOWCE_MATH
extern "C" void evo_flowce_math_draw(const char *, const char *, unsigned, int);
#endif
#ifdef EVO_FLOWCE_EDIT
#include "mathedit.h"
#include "ui_math.h"
#endif

extern "C" {
char evo_giac_input[64];
char evo_giac_output[160];
unsigned evo_giac_input_length;
unsigned evo_giac_evaluations;
unsigned evo_giac_status;
unsigned evo_giac_caret;
}

static void append(char c) {
    if (evo_giac_input_length + 1 >= sizeof evo_giac_input) {
        evo_giac_status = 3;
        return;
    }
#ifdef EVO_FLOWCE_EDIT
    memmove(evo_giac_input + evo_giac_caret + 1,
            evo_giac_input + evo_giac_caret,
            evo_giac_input_length - evo_giac_caret + 1);
    evo_giac_input[evo_giac_caret++] = c;
    ++evo_giac_input_length;
#else
    evo_giac_input[evo_giac_input_length++] = c;
    evo_giac_caret = evo_giac_input_length;
#endif
    evo_giac_input[evo_giac_input_length] = 0;
    evo_giac_status = 0;
}

static void handle_key(uint16_t key) {
#ifdef EVO_FLOWCE_EDIT
    if (key == 0xe003 || key == 0xe002) {
        int position = mi_move(evo_giac_input, (int)evo_giac_input_length,
                               (int)evo_giac_caret, key == 0xe003 ? 0 : 1,
                               ui_math_metrics(4, MI_F_CALLBOX | MI_F_HINTS));
        if (position >= 0) evo_giac_caret = (unsigned)position;
        return;
    }
#endif
    if (key == EVO4_KEY_ENTER) {
        if (!evo_giac_input_length) {
            evo_giac_status = 2;
            return;
        }
        int result = evo_giac_eval(evo_giac_input, evo_giac_output,
                                   sizeof evo_giac_output);
        evo_giac_status = result >= 0 ? 1 : 4;
        ++evo_giac_evaluations;
        return;
    }
    if (key == 0xe00e) {
#ifdef EVO_FLOWCE_EDIT
        int position = (int)evo_giac_caret;
        if (me_backspace(evo_giac_input, &position)) {
            evo_giac_caret = (unsigned)position;
            evo_giac_input_length = (unsigned)strlen(evo_giac_input);
        } else if (evo_giac_caret) {
            memmove(evo_giac_input + evo_giac_caret - 1,
                    evo_giac_input + evo_giac_caret,
                    evo_giac_input_length - evo_giac_caret + 1);
            --evo_giac_caret;
            --evo_giac_input_length;
        }
#else
        if (evo_giac_input_length) evo_giac_input[--evo_giac_input_length] = 0;
        evo_giac_caret = evo_giac_input_length;
#endif
        evo_giac_status = 0;
        return;
    }
    if (key == 0xe00b) {
        evo_giac_input_length = 0;
        evo_giac_input[0] = 0;
        evo_giac_caret = 0;
        evo_giac_status = 0;
        return;
    }
    if (key >= 0xe401 && key <= 0xe40a) {
        append((char)('0' + key - 0xe401));
        return;
    }
    if (key >= 0xe800 && key <= 0xe819) {
        append((char)('A' + key - 0xe800));
        return;
    }
    switch (key) {
        case 0xe428: append('+'); break;
        case 0xe429: append('-'); break;
        case 0xe42a: append('*'); break;
        case 0xe42b: case 0xe6c2:
#ifdef EVO_FLOWCE_EDIT
            { int position = (int)evo_giac_caret;
              if (me_key(evo_giac_input, sizeof evo_giac_input, &position, '/')) {
                  evo_giac_caret = (unsigned)position;
                  evo_giac_input_length = (unsigned)strlen(evo_giac_input);
              } else append('/'); }
#else
            append('/');
#endif
            break;
        case 0xe42c: append('^'); break;
        case 0xe410:
#ifdef EVO_FLOWCE_EDIT
            { int position = (int)evo_giac_caret;
              if (me_key(evo_giac_input, sizeof evo_giac_input, &position, '(')) {
                  evo_giac_caret = (unsigned)position;
                  evo_giac_input_length = (unsigned)strlen(evo_giac_input);
              } else append('('); }
#else
            append('(');
#endif
            break;
        case 0xe411:
#ifdef EVO_FLOWCE_EDIT
            { int position = (int)evo_giac_caret;
              if (me_key(evo_giac_input, sizeof evo_giac_input, &position, ')')) {
                  evo_giac_caret = (unsigned)position;
                  evo_giac_input_length = (unsigned)strlen(evo_giac_input);
              } else append(')'); }
#else
            append(')');
#endif
            break;
        case 0xe417: append(','); break;
        case 0xe41f:
#ifdef EVO_FLOWCE_EDIT
            { int position = (int)evo_giac_caret;
              if (me_key(evo_giac_input, sizeof evo_giac_input, &position,
                         ME_SQUARE)) {
                  evo_giac_caret = (unsigned)position;
                  evo_giac_input_length = (unsigned)strlen(evo_giac_input);
              } }
#else
            append('^'); append('2');
#endif
            break;
        default: break;
    }
}

static void draw(void) {
#ifdef EVO_FLOWCE_MATH
    evo_flowce_math_draw(evo_giac_input, evo_giac_output, evo_giac_status,
                         (int)evo_giac_caret);
#else
    const uint16_t bg = 0xffffu;
    const uint16_t ink = 0x18c3u;
    const uint16_t blue = 0x19f5u;
    const uint16_t pale = 0xe73cu;
    evo4_fill(0, 0, 320, 240, bg);
    evo4_fill(0, 0, 320, 32, blue);
    evo4_text(9, 8, "FLOWEVO", bg);
    evo4_fill(8, 42, 304, 65, pale);
    evo4_text(18, 48, "EXPRESSION", ink);
    evo4_flowce_text(18, 88, evo_giac_input, pale, ink);
    evo4_fill(8, 116, 304, 84, pale);
    evo4_text(18, 123, "ANSWER", ink);
    evo4_flowce_text(18, 165, evo_giac_output, pale, ink);
    const char *status = evo_giac_status == 1 ? "GIAC READY" :
                         evo_giac_status == 2 ? "EMPTY INPUT" :
                         evo_giac_status == 3 ? "INPUT FULL" :
                         evo_giac_status == 4 ? "EVAL ERROR" : "TYPE AN EXPRESSION";
    evo4_text(10, 217, status, ink);
#endif
}

extern "C" void evo_giac_ui_event(uint8_t *event, void *) {
    uint16_t key = evo4_event_key(event);
#ifdef EVO_FLOWCE_SPLASH
    if (!key && !evo_giac_input_length && !evo_giac_evaluations) {
        evo_flowce_present();
        return;
    }
#endif
    if (key) handle_key(key);
    draw();
}
