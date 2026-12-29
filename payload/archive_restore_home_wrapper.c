/* Disposable emulator Home callback experiment. Never install on hardware. */
#include <stdint.h>

#ifndef EVO_RESTORE_ENTRY
#error EVO_RESTORE_ENTRY is required
#endif

uint32_t evo_entry(uint32_t a, uint32_t b, uint32_t c, uint32_t d) {
    volatile uint32_t *marker = (volatile uint32_t *)0x2014065cu;
#ifdef EVO_REQUIRED_CHECKPOINT
    if (*(volatile uint32_t *)0x20140658u != EVO_REQUIRED_CHECKPOINT)
        return ((uint32_t (*)(uint32_t, uint32_t, uint32_t, uint32_t))
                0x004d630du)(a, b, c, d);
#endif
    if (*marker == 0u) {
        *marker = 1u;
        *marker = ((uint32_t (*)(void *, uint32_t, uint32_t))
                   EVO_RESTORE_ENTRY)(0, 0u, 0u);
    }
    return ((uint32_t (*)(uint32_t, uint32_t, uint32_t, uint32_t))
            0x004d630du)(a, b, c, d);
}
