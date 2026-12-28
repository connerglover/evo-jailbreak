/* Second original unsigned App for the experimental Archive hub. */
#include <stdint.h>

int evo_entry(const uint8_t *event, void *out) {
    if (!event)
        return 0;
    if (!event[0]) {
        uint16_t token = (uint16_t)event[2] | ((uint16_t)event[3] << 8);
        if (token == 0xe0c8u && out) {
            *(volatile uint16_t *)out = 0xec07u;
            return 1;
        }
        return 0;
    }
    volatile uint16_t *screen = (volatile uint16_t *)0x2006d800u;
    for (int y = 0; y < 240; ++y) {
        for (int x = 0; x < 320; ++x) {
            uint16_t color = 0x07e0u;
            if (x > 80 && x < 240 && y > 40 && y < 200)
                color = 0xffffu;
            if (x > 120 && x < 200 && y > 80 && y < 160)
                color = 0xf800u;
            screen[y * 320 + x] = color;
        }
    }
    return 0;
}
