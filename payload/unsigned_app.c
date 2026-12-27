/* Independent native App callback for the unsigned-image experiment.
 * Emulator only until the image's storage and launch path work on hardware.
 */
#include <stdint.h>

int evo_entry(const uint8_t *event, void *out) {
    (void)out;
    if (!event || !event[0])
        return 0;

    volatile uint16_t *screen = (volatile uint16_t *)0x2006d800u;
    for (int y = 0; y < 240; ++y) {
        for (int x = 0; x < 320; ++x) {
            uint16_t color = 0x0014u;
            if (y < 32 || y > 207 || x < 12 || x > 307)
                color = 0x04ffu;
            if (x >= 100 && x < 220 && y >= 64 && y < 176) {
                int left = x < 120;
                int bar = (y < 84 || (y >= 110 && y < 130) || y >= 156);
                if (left || bar)
                    color = 0xfd20u;
            }
            screen[y * 320 + x] = color;
        }
    }
    return 0;
}
