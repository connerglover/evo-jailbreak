/* Emulator-only OS 7.1.0.4421 Archive-to-RAM restore experiment.
 * The fixed EVMOD fixture and RAM variable list are not a hardware API.
 */
#include <stdint.h>

#define TAG(n) (((n) << 1) | 1u)
#define HEADER 0x00ffffd4u
#define LIST 0x2017dbd4u
#ifndef EVO_EXPECT_OS_WORD
#define EVO_EXPECT_OS_WORD 0xf0002500u
#endif

uint32_t evo_entry(void *self, uint32_t nargs, uint32_t nkw) {
    (void)self;
    (void)nargs;
    (void)nkw;
    volatile uint32_t *header = (volatile uint32_t *)(uintptr_t)HEADER;
    volatile uint32_t *list = (volatile uint32_t *)(uintptr_t)LIST;
    if (*(volatile uint32_t *)0x00382504u != EVO_EXPECT_OS_WORD ||
            *(volatile uint32_t *)0x00384a5cu != 0xb08db5f0u)
        return TAG(44);
    if (header[0] != 0x23455432u ||
            *(volatile uint8_t *)(uintptr_t)(HEADER + 4u) != 255u ||
            header[3] != 17u || header[4] != 43u ||
            header[7] != 0xe815e804u || header[8] != 0xe80ee80cu)
        return TAG(45);
    uint32_t first = list[0], last = list[9];
    if (first < 0x20140000u || first >= 0x20180000u ||
            last < 0x20140000u || last >= 0x20180000u ||
            *(volatile uint32_t *)(uintptr_t)last != 16u)
        return TAG(46);
    ((uint32_t (*)(void *, uint32_t))0x0044ddf9u)((void *)list, 0u);
    return *(volatile uint8_t *)(uintptr_t)(HEADER + 4u) == 0u ?
        TAG(42) : TAG(47);
}
