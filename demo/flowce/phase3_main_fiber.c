// Cooperative application fiber for SmartPad callbacks on OS 7.1.0.4421.
// The stack top remains an emulator trial address, not an OS allocation.
#include <stdint.h>

struct evo_context { uint32_t r4_r11[8], sp, pc; };
extern void evo_context_switch(struct evo_context *, const struct evo_context *);
extern void evo_main_fiber_enter(void);

static struct evo_context callback_context, fiber_context;
volatile unsigned evo_main_fiber_state_code; // 0: new, 1: active, 2: body returned
volatile unsigned evo_ce_input_yields;
volatile unsigned evo_ce_input_resumes;
volatile unsigned evo_main_fiber_finishes;

unsigned evo_main_fiber_state(void) { return evo_main_fiber_state_code; }

void evo_main_fiber_start(void) {
    if (evo_main_fiber_state_code) return;
    evo_main_fiber_state_code = 1;
    fiber_context.sp = 0x20160000u;
    fiber_context.pc = (uintptr_t)evo_main_fiber_enter;
    evo_context_switch(&callback_context, &fiber_context);
}

void evo_main_fiber_resume(void) {
    if (evo_main_fiber_state_code != 1) return;
    evo_context_switch(&callback_context, &fiber_context);
}

void evo_input_yield(void) {
    ++evo_ce_input_yields;
    evo_context_switch(&fiber_context, &callback_context);
    ++evo_ce_input_resumes;
}

__attribute__((noreturn)) void evo_main_fiber_done(void) {
    evo_main_fiber_state_code = 2;
    ++evo_main_fiber_finishes;
    evo_context_switch(&fiber_context, &callback_context);
    for (;;) { /* finished fibers must never be resumed */ }
}
