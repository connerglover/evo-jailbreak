// Cooperative application fiber for SmartPad callbacks on OS 7.1.0.4421.
// The original fixed stack is an emulator trial address. The callback-fiber
// variant places it within the category 0 OS allocation.
#include <stdint.h>

#ifdef EVO_MAIN_CALLBACK_FIBER_TRIAL
extern uint8_t __data_start, __bss_end;
#ifndef EVO_MAIN_HEAP_BYTES
#define EVO_MAIN_HEAP_BYTES 100000u
#endif
#endif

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
#ifdef EVO_MAIN_CALLBACK_FIBER_TRIAL
    uintptr_t base;
    __asm volatile("mov %0, r9" : "=r"(base));
    /* The first context switch restores r9 from the new fiber's saved r4-r11. */
    fiber_context.r4_r11[5] = (uint32_t)base;
    fiber_context.sp = base + (uintptr_t)(&__bss_end - &__data_start) +
                       76800u + EVO_MAIN_HEAP_BYTES + 32768u;
#else
    fiber_context.sp = 0x20160000u;
#endif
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
