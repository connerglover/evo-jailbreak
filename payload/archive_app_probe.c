/* Visible unsigned callback through SmartPad's existing Home slot.
 * Archive XIP supplies the code; the stock SmartPad callback draws first.
 * This is an emulator probe, not a standalone installed App.
 */
#include <stdint.h>

typedef int (*app_callback)(uint8_t *, void *);

int evo_entry(uint8_t *event, void *out) {
    int result = ((app_callback)0x006743ddu)(event, out);
    if (event && event[0] != 0) {
        volatile uint16_t *draw = (volatile uint16_t *)0x2006d800u;
        for (int y = 70; y < 170; ++y)
            for (int x = 20; x < 300; ++x)
                draw[y * 320 + x] = 0x0b1fu;
    }
    return result;
}
