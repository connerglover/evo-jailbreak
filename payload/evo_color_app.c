/* Small original App for the unsigned Archive install path. Hardware unverified.
 * Launch paints blue, Up paints red, and Y= returns to Home.
 */
#include <stdint.h>

int evo_entry(const uint8_t *event, void *out) {
    if (!event)
        return 0;
    uint16_t background, accent;
    if (event[0]) {
        background = 0x0014u;
        accent = 0x04ffu;
    } else {
        uint16_t token = (uint16_t)event[2] | ((uint16_t)event[3] << 8);
        if (token == 0xe004u) {
            background = 0xf800u;
            accent = 0xffe0u;
        } else if (token == 0xe0c8u && out) {
            *(volatile uint16_t *)out = 0xec07u;
            return 1;
        } else {
            return 0;
        }
    }
    volatile uint16_t *screen = (volatile uint16_t *)0x2006d800u;
    for (int y = 0; y < 240; ++y) {
        for (int x = 0; x < 320; ++x) {
            uint16_t color = background;
            if ((x > 40 && x < 280 && y > 100 && y < 140) ||
                (x > 120 && x < 200 && y > 40 && y < 200))
                color = accent;
            screen[y * 320 + x] = color;
        }
    }
    return 0;
}
