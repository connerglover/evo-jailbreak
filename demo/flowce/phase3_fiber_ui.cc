// Emulator-only proof that a blocking application can yield to SmartPad events.
// The fiber stack is experimental, not an OS-owned hardware reservation.
#include <stdint.h>
#include "phase4_services.h"

extern "C" int evo_giac_eval(const char *, char *, unsigned);
extern "C" void evo_fiber_enter(void);

struct evo_context { uint32_t r4_r11[8], sp, pc; };
extern "C" void evo_context_switch(evo_context *save,
                                     const evo_context *restore);

extern "C" {
char evo_giac_input[64];
char evo_giac_output[160];
unsigned evo_giac_input_length;
unsigned evo_giac_evaluations;
unsigned evo_giac_status;
volatile unsigned evo_fiber_yields;
volatile unsigned evo_fiber_resumes;
volatile unsigned evo_fiber_frame_errors;
volatile unsigned evo_fiber_destructed;
}

struct FrameGuard {
    volatile uint32_t stamp;
    ~FrameGuard() { ++evo_fiber_destructed; }
};

static evo_context callback_context;
static evo_context fiber_context;
static volatile uint16_t queued_key;
static unsigned started;

static uint16_t wait_key(void) {
    for (;;) {
        if (queued_key) {
            uint16_t key = queued_key;
            queued_key = 0;
            return key;
        }
        ++evo_fiber_yields;
        evo_context_switch(&fiber_context, &callback_context);
        ++evo_fiber_resumes;
    }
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
    FrameGuard frame{0x46ce84e0u};
    draw();
    for (;;) {
        uint16_t key = wait_key();
        if (frame.stamp != 0x46ce84e0u) ++evo_fiber_frame_errors;
        if (key == 0xe00bu) return; // make the lifetime observable; not used in this probe
        if (key == EVO4_KEY_ENTER && evo_giac_input_length) {
            int status = evo_giac_eval(evo_giac_input, evo_giac_output,
                                       sizeof evo_giac_output);
            evo_giac_status = status >= 0 ? 1u : 4u;
            ++evo_giac_evaluations;
        } else if (key >= 0xe401 && key <= 0xe40a) {
            append((char)('0' + key - 0xe401));
        } else if (key == 0xe428) {
            append('+');
        }
        draw();
    }
}

extern "C" void evo_giac_ui_event(uint8_t *event, void *) {
    uint16_t key = evo4_event_key(event);
    if (!started) {
        started = 1;
        fiber_context.sp = 0x20160000u;
        fiber_context.pc = (uintptr_t)evo_fiber_enter;
        evo_context_switch(&callback_context, &fiber_context);
        return;
    }
    if (!key) return;
    queued_key = key;
    evo_context_switch(&callback_context, &fiber_context);
}
