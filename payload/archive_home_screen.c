/* Minimal independent Archive screen for the seventeenth Home tile.
 * This is emulator-only code, not an installed OS App image.
 */
#include <stdint.h>
int evo_entry(uint8_t *event, void *out) {
    (void)out;
    if (event && event[0]) {
        volatile uint16_t *draw = (volatile uint16_t *)0x2006d800u;
        for (int y = 0; y < 240; ++y)
            for (int x = 0; x < 320; ++x)
                draw[y * 320 + x] = 0x07e0u;
    }
    return 0;
}
