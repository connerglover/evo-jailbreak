/* Emulator-only fixed-RAM bootstrap for testing the full r9 PIC link.
 * A real loader must allocate RAM and apply dynamic relocations instead.
 */
#include <stdint.h>

extern uint8_t __data_start, __data_end, __data_load_start;

void evo_pic_bootstrap(void) {
    volatile uint32_t *guard = (volatile uint32_t *)0x2009c7b8u;
    if (*guard == 0x4d41494eu) return;
    uint8_t *destination = &__data_start;
    const uint8_t *source = &__data_load_start;
    while (destination < &__data_end) *destination++ = *source++;
}
