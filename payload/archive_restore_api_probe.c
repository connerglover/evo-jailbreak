/* Read-only emulator probe of a candidate restore-list pointer. */
#include <stdint.h>

#define TAG(n) (((n) << 1) | 1u)
#define HEADER 0x00ffffd4u
#define LIST 0x2017dbd4u

uint32_t evo_entry(void *self, uint32_t nargs, uint32_t nkw) {
    (void)self;
    (void)nargs;
    (void)nkw;
    if (*(volatile uint32_t *)0x00382504u != 0xf0002500u ||
            *(volatile uint32_t *)0x00384a5cu != 0xb08db5f0u)
        return TAG(44);
    volatile uint32_t *header = (volatile uint32_t *)(uintptr_t)HEADER;
    volatile uint32_t *list = (volatile uint32_t *)(uintptr_t)LIST;
    if (header[0] != 0x23455432u ||
            *(volatile uint8_t *)(uintptr_t)(HEADER + 4u) != 255u ||
            header[3] != 17u || header[4] != 43u ||
            header[7] != 0xe815e804u || header[8] != 0xe80ee80cu)
        return TAG(45);
    if (list[9] != 0x200f21f0u) return TAG(46);
    return TAG(42);
}
