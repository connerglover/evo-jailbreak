/* Emulator-only PIC bootstrap for the guest-delivered diagnostic image.
 * The owned-data mode allocates RAM and applies dynamic relocations.
 */
#include <stdint.h>

extern uint8_t __data_start, __data_end, __data_load_start;

#ifdef EVO_MAIN_PIC_OWNED_DATA_TRIAL
extern uint8_t __bss_start, __bss_end;
extern uint8_t __rel_dyn_start, __rel_dyn_end;
#ifdef EVO_MAIN_XIP_RELOC_TRIAL
extern uint8_t __image_base;
#endif
typedef uint32_t (*allocate_fn)(uint32_t kind, uint32_t bytes);
#ifdef EVO_MAIN_PIC_OWNED_WORK_TRIAL
#ifndef EVO_MAIN_HEAP_BYTES
#define EVO_MAIN_HEAP_BYTES 100000u
#endif
#ifdef EVO_MAIN_CALLBACK_FIBER_TRIAL
/* Keep a 32 KiB fiber stack and reserve 8 KiB above it for short callbacks. */
#define WORK_BYTES (76800u + EVO_MAIN_HEAP_BYTES + 40960u)
#define CACHED_HANDLE ((volatile uint32_t *)0x2009c7b4u)
#define CACHED_BASE ((volatile uint32_t *)0x2009c7c0u)
#define CATEGORY0_HEADER ((volatile uint32_t *)0x2009b21cu)
#else
#define WORK_BYTES (76800u + EVO_MAIN_HEAP_BYTES + 32768u)
#endif
#else
#define WORK_BYTES 0u
#endif

__attribute__((noreturn)) static void fail(uint32_t code) {
    *(volatile uint32_t *)0x2009c798u = code;
    __asm volatile("bkpt #0");
    for (;;) {}
}

/* Returns the OS handle; its first word is the movable RAM base. */
uint32_t evo_pic_bootstrap(
#ifdef EVO_MAIN_XIP_RELOC_TRIAL
    uintptr_t actual_entry
#else
    void
#endif
) {
#ifdef EVO_MAIN_XIP_RELOC_TRIAL
    uintptr_t linked_flash = (uintptr_t)&__image_base;
    uintptr_t flash_delta = actual_entry - linked_flash;
#else
    uintptr_t flash_delta = 0;
#endif
    uintptr_t linked_data = (uintptr_t)&__data_start;
    uintptr_t linked_end = (uintptr_t)&__bss_end;
    uintptr_t initialized_end = (uintptr_t)&__bss_start;
    uint32_t length = (uint32_t)(linked_end - linked_data);
    if (length < 0x1000u || length > 0x30000u) fail(0x101u);
    uint32_t request = length + WORK_BYTES;
#ifdef EVO_MAIN_CALLBACK_FIBER_TRIAL
    uint32_t cached = *CACHED_HANDLE;
    if (cached) {
        uintptr_t saved_base = *CACHED_BASE;
        uintptr_t current_base = *(volatile uint32_t *)cached;
        if (current_base != saved_base || *CATEGORY0_HEADER != saved_base - 8u)
            fail(0x105u); /* A moved fiber stack cannot be resumed safely. */
        return cached;
    }
#endif
    allocate_fn allocate = (allocate_fn)0x00451021u;
    uint32_t handle = allocate(0u, request);
    if (!handle) fail(0x102u);
    uintptr_t actual_data = *(volatile uint32_t *)handle;
    if (actual_data < 0x20000000u || actual_data + request > 0x20180000u ||
        (actual_data & 3u) != 0u) fail(0x103u);

    uint8_t *destination = (uint8_t *)actual_data;
    const uint8_t *source = (const uint8_t *)((uintptr_t)&__data_load_start +
                                              flash_delta);
    for (uint32_t i = 0; i < initialized_end - linked_data; ++i)
        destination[i] = source[i];

    const uint32_t *rel = (const uint32_t *)((uintptr_t)&__rel_dyn_start +
                                              flash_delta);
    const uint32_t *rel_end = (const uint32_t *)((uintptr_t)&__rel_dyn_end +
                                                  flash_delta);
    for (; rel < rel_end; rel += 2) {
        uintptr_t site = rel[0];
        if (rel[1] != 23u) fail(0x104u); /* R_ARM_RELATIVE */
        if (site < linked_data || site >= initialized_end) continue;
        uint32_t *word = (uint32_t *)(actual_data + site - linked_data);
        uintptr_t value = *word;
        if (value >= linked_data && value <= linked_end)
            *word = (uint32_t)(actual_data + value - linked_data);
#ifdef EVO_MAIN_XIP_RELOC_TRIAL
        else if (value >= linked_flash &&
                 value <= (uintptr_t)&__data_load_start + initialized_end - linked_data)
            *word = (uint32_t)(value + flash_delta);
#endif
    }
#ifdef EVO_MAIN_CALLBACK_FIBER_TRIAL
    *CACHED_BASE = (uint32_t)actual_data;
    *CACHED_HANDLE = handle;
#endif
    return handle;
}
#else

void evo_pic_bootstrap(void) {
    volatile uint32_t *guard = (volatile uint32_t *)0x2009c7b8u;
    if (*guard == 0x4d41494eu) return;
    uint8_t *destination = &__data_start;
    const uint8_t *source = &__data_load_start;
    while (destination < &__data_end) *destination++ = *source++;
}
#endif
