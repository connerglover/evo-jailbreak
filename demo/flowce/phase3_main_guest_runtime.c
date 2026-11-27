// Emulator-only upstream main1() startup through the SmartPad callback.
// All storage and several OS settings are diagnostic placeholders.
#include <stddef.h>
#include <stdint.h>
#include "phase4_services.h"

extern uint8_t __data_start, __data_end, __data_load_start;
extern uint8_t __bss_start, __bss_end;
extern void (*__init_array_start[])(void);
extern void (*__init_array_end[])(void);
extern void evo_flowce_display_init(void);
extern void sync_screen(void);
extern void evo_flowce_stack_bounds(size_t bottom, size_t top);
extern void evo_main_fiber_start(void);
extern void evo_main_fiber_resume(void);
extern unsigned evo_main_fiber_state(void);
extern void evo_input_offer(uint16_t raw);
extern int flowce_main1(void) __asm__("_Z5main1v");

#define MARKER (*(volatile uint32_t *)0x2009c798u)
volatile unsigned evo_main_startup_phase;
volatile int evo_main_return_code;
volatile unsigned evo_main_guest_events;
volatile unsigned evo_main_guest_key_events;
volatile unsigned evo_main_last_event_word;
volatile unsigned evo_main_last_raw_key;

void *_sbrk(ptrdiff_t increment) {
    // Indexed framebuffer is [0x200b2000, 0x200c4c00).
    static uintptr_t cursor = 0x200c4c00u;
    uintptr_t old = cursor;
    uintptr_t next = (old + (uintptr_t)increment + 7u) & ~7u;
    if (increment < 0 || next < old || next > 0x200f0000u) return (void *)-1;
    cursor = next;
    return (void *)old;
}

static void initialize_image(void) {
    uint8_t *dst = &__data_start;
    const uint8_t *src = &__data_load_start;
    while (dst < &__data_end) *dst++ = *src++;
    for (dst = &__bss_start; dst < &__bss_end; ++dst) *dst = 0;
    for (void (**ctor)(void) = __init_array_start;
         ctor < __init_array_end; ++ctor) (*ctor)();
}

void evo_fiber_body(void) {
    evo_main_startup_phase = 2;
    evo_flowce_stack_bounds(0x20120000u, 0x20160000u);
    evo_main_return_code = flowce_main1();
    evo_main_startup_phase = 3;
}

void evo_app_main(uint8_t *event, void *context) {
    (void)context;
    volatile uint32_t *guard = (volatile uint32_t *)0x2009c7b8u;
    ++evo_main_guest_events;
    if (event) evo_main_last_event_word = (unsigned)event[0] | (unsigned)event[1] << 8 |
                                          (unsigned)event[2] << 16 | (unsigned)event[3] << 24;
    if (*guard != 0x4d41494eu) {
        initialize_image();
        *guard = 0x4d41494eu;
        evo_main_startup_phase = 1;
        evo_flowce_display_init();
#ifdef EVO_MAIN_DIRECT_POLL
        evo_main_startup_phase = 2;
        evo_flowce_stack_bounds(0x20160000u, 0x20180000u);
        evo_main_return_code = flowce_main1();
        evo_main_startup_phase = 3;
#else
        evo_main_fiber_start();
#endif
#ifndef EVO_MAIN_DIRECT_POLL
    } else if (evo_main_fiber_state() == 1) {
        uint16_t raw = evo4_event_key(event);
        evo_main_last_raw_key = raw;
        if (raw) {
            ++evo_main_guest_key_events;
            evo_input_offer(raw);
            evo_main_fiber_resume();
        }
#endif
    }
    sync_screen();
    MARKER = 0x4fu;
}
