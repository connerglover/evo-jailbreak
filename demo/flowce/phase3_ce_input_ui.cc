// Exercise FlowCE's GetKey/getkey contract on the SmartPad event fiber.
// This is the keyboard service used by a future main1 launch, not main1 yet.
#include <stdint.h>
#include "k_defs.h"
#include "phase4_services.h"

extern "C" int evo_giac_eval(const char *, char *, unsigned);
extern "C" void evo_fiber_enter(void);
extern "C" void evo_input_offer(uint16_t);
extern "C" void GetKey(int *);
extern "C" void get_time(int *, int *);
extern "C" double millis(void);

struct evo_context { uint32_t r4_r11[8], sp, pc; };
extern "C" void evo_context_switch(evo_context *, const evo_context *);

extern "C" {
char evo_giac_input[64];
char evo_giac_output[160];
unsigned evo_giac_input_length;
unsigned evo_giac_evaluations;
unsigned evo_giac_status;
volatile unsigned evo_ce_input_yields;
volatile unsigned evo_ce_input_resumes;
volatile unsigned evo_ce_input_frame_errors;
volatile unsigned evo_ce_clock_hour;
volatile unsigned evo_ce_clock_minute;
volatile unsigned evo_ce_clock_ticks_seen;
}

static evo_context callback_context, fiber_context;
static unsigned started;

extern "C" void evo_input_yield(void) {
    ++evo_ce_input_yields;
    evo_context_switch(&fiber_context, &callback_context);
    ++evo_ce_input_resumes;
}

static void draw(void) {
    const uint16_t bg = 0xffffu, ink = 0x18c3u, blue = 0x19f5u;
    evo4_fill(0, 0, 320, 240, bg);
    evo4_fill(0, 0, 320, 32, blue);
    evo4_text(9, 8, "FLOWEVO", bg);
    evo4_text(12, 55, "EXPRESSION", ink);
    evo4_flowce_text(12, 95, evo_giac_input, bg, ink);
    evo4_text(12, 135, "ANSWER", ink);
    evo4_flowce_text(12, 175, evo_giac_output, bg, ink);
}

static void append(char c) {
    if (evo_giac_input_length + 1 >= sizeof evo_giac_input) return;
    evo_giac_input[evo_giac_input_length++] = c;
    evo_giac_input[evo_giac_input_length] = 0;
}

extern "C" void evo_fiber_body(void) {
    volatile uint32_t frame = 0x84e0ce42u;
    int hour, minute;
    get_time(&hour, &minute);
    evo_ce_clock_hour = (unsigned)hour;
    evo_ce_clock_minute = (unsigned)minute;
    evo_ce_clock_ticks_seen = millis() > 0.0;
    draw();
    for (;;) {
        int key;
        GetKey(&key);
        if (frame != 0x84e0ce42u) ++evo_ce_input_frame_errors;
        if (key == KEY_CTRL_EXE && evo_giac_input_length) {
            int result = evo_giac_eval(evo_giac_input, evo_giac_output,
                                       sizeof evo_giac_output);
            evo_giac_status = result >= 0 ? 1u : 4u;
            ++evo_giac_evaluations;
        } else if (key >= KEY_CHAR_0 && key <= KEY_CHAR_9) {
            append((char)key);
        } else if (key == KEY_CHAR_PLUS) {
            append('+');
        }
        draw();
    }
}

extern "C" void evo_giac_ui_event(uint8_t *event, void *) {
    uint16_t raw = evo4_event_key(event);
    if (!started) {
        started = 1;
        fiber_context.sp = 0x20160000u;
        fiber_context.pc = (uintptr_t)evo_fiber_enter;
        evo_context_switch(&callback_context, &fiber_context);
        return;
    }
    if (!raw) return;
    evo_input_offer(raw);
    evo_context_switch(&callback_context, &fiber_context);
}
