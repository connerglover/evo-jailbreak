#include "palette.h"

static uint32_t step;

void palette_reset(void) {
    step = 0;
}

uint16_t palette_next(void) {
    ++step;
    return step == 1u ? 0x07ffu : step == 2u ? 0xf800u : 0x07e0u;
}
