#include <stddef.h>
#include <stdint.h>

extern uint8_t __data_start, __data_end, __data_load_start;
extern uint8_t __bss_start, __bss_end;
extern void (*__init_array_start[])(void);
extern void (*__init_array_end[])(void);
extern int main(void);
extern volatile unsigned phase3_pass_mask;

#define MARKER (*(volatile uint32_t *)0x2009c798u)

void *_sbrk(ptrdiff_t increment) {
    static uintptr_t cursor = 0x200b2000u;
    uintptr_t old = cursor;
    uintptr_t next = (old + (uintptr_t)increment + 7u) & ~7u;
    if (increment < 0 || next < old || next > 0x200f0000u) return (void *)-1;
    cursor = next;
    return (void *)old;
}

void evo_guest_run(void) {
    MARKER = 0x31;
    uint8_t *dst = &__data_start;
    const uint8_t *src = &__data_load_start;
    while (dst < &__data_end) *dst++ = *src++;
    for (dst = &__bss_start; dst < &__bss_end; ++dst) *dst = 0;
    MARKER = 0x32;
    for (void (**ctor)(void) = __init_array_start;
         ctor < __init_array_end; ++ctor) (*ctor)();
    MARKER = 0x33;
    int result = main();
    MARKER = (result == 0 ? 0x40u : 0x80u) | (phase3_pass_mask & 15u);
}
