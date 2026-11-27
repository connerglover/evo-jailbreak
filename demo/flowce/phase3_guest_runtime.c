#include <stddef.h>
#include <stdint.h>

extern uint8_t __data_start, __data_end, __data_load_start;
extern uint8_t __bss_start, __bss_end;
extern void (*__init_array_start[])(void);
extern void (*__init_array_end[])(void);
#ifdef EVO_GIAC_UI
extern void evo_giac_init(void);
extern void evo_giac_ui_event(uint8_t *event, void *context);
#else
extern int main(void);
extern volatile unsigned phase3_pass_mask;
#endif

#define MARKER (*(volatile uint32_t *)0x2009c798u)

void *_sbrk(ptrdiff_t increment) {
#ifdef EVO_FLOWCE_SPLASH
    // The upstream indexed framebuffer occupies [0x200b2000, 0x200c4c00).
    static uintptr_t cursor = 0x200c4c00u;
#else
    static uintptr_t cursor = 0x200b2000u;
#endif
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

#ifdef EVO_GIAC_UI
#ifdef EVO_FLOWCE_SPLASH
extern void evo_flowce_splash(void);
#endif
void evo_app_main(uint8_t *event, void *context) {
    volatile uint32_t *guard = (volatile uint32_t *)0x2009c7b8u;
    if (*guard != 0x47494143u) {
        initialize_image();
        evo_giac_init();
        *guard = 0x47494143u;
#ifdef EVO_FLOWCE_SPLASH
        evo_flowce_splash();
        MARKER = 0x4fu;
        return;
#endif
    }
    evo_giac_ui_event(event, context);
    MARKER = 0x4fu;
}
#else
void evo_guest_run(void) {
    MARKER = 0x31;
    initialize_image();
    MARKER = 0x33;
    int result = main();
    MARKER = (result == 0 ? 0x40u : 0x80u) | (phase3_pass_mask & 15u);
}
#endif
