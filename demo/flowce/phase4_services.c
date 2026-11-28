#include "phase4_services.h"

// Small UI probes do not own a Newlib heap. The full-image runtime overrides
// this with a bounded remaining-space query for optional menu preparation.
__attribute__((weak)) int evo_heap_free_bytes(void) { return 0; }

// SmartPad's 320x240 drawing buffer. The OS eventually blits it to the
// portrait 240x320 RGB565 LCD framebuffer. OS 7.1.0.4421 only.
#define DRAW ((volatile uint16_t *)0x2006d800u)

uint16_t evo4_rgb555_to_rgb565(uint16_t c) {
    uint32_t r = (c >> 10) & 31u, g = (c >> 5) & 31u, b = c & 31u;
    return (uint16_t)((r << 11) | (((g << 1) | (g >> 4)) << 5) | b);
}

uint16_t evo4_event_key(const uint8_t *event) {
    return event && event[0] == 0 ?
        (uint16_t)event[2] | ((uint16_t)event[3] << 8) : 0;
}

uint32_t evo4_rtc_seconds(void) {
    // NS RTC TIME: sec[5:0], min[11:6], hour[16:12] on OS 7.1.0.4421.
    uint32_t raw = *(volatile const uint32_t *)0x40102044u;
    return (raw & 63u) + (((raw >> 6) & 63u) * 60u) +
           (((raw >> 12) & 31u) * 3600u);
}

uint32_t evo4_ticks_32768(void) {
    // BSP timer channel 0 is an always-running 32,768 Hz down-counter.
    return ~*(volatile const uint32_t *)0x40101000u;
}

void evo4_fill(int x, int y, int width, int height, uint16_t c) {
    if (width <= 0 || height <= 0) return;
    int x1 = x + width, y1 = y + height;
    if (x < 0) x = 0;
    if (y < 0) y = 0;
    if (x1 > EVO4_SCREEN_WIDTH) x1 = EVO4_SCREEN_WIDTH;
    if (y1 > EVO4_SCREEN_HEIGHT) y1 = EVO4_SCREEN_HEIGHT;
    for (int row = y; row < y1; ++row)
        for (int col = x; col < x1; ++col)
            DRAW[row * EVO4_SCREEN_WIDTH + col] = c;
}

void evo4_line(int x0, int y0, int x1, int y1, uint16_t c) {
    int dx = x1 - x0, dy = y1 - y0;
    int sx = dx < 0 ? -1 : 1, sy = dy < 0 ? -1 : 1;
    if (dx < 0) dx = -dx;
    if (dy < 0) dy = -dy;
    int error = dx - dy;
    for (;;) {
        evo4_fill(x0, y0, 1, 1, c);
        if (x0 == x1 && y0 == y1) break;
        int twice = error * 2;
        if (twice > -dy) { error -= dy; x0 += sx; }
        if (twice < dx) { error += dx; y0 += sy; }
    }
}

static const uint8_t letters[26][5] = {
    {0x7e,0x11,0x11,0x11,0x7e}, {0x7f,0x49,0x49,0x49,0x36},
    {0x3e,0x41,0x41,0x41,0x22}, {0x7f,0x41,0x41,0x22,0x1c},
    {0x7f,0x49,0x49,0x49,0x41}, {0x7f,0x09,0x09,0x09,0x01},
    {0x3e,0x41,0x49,0x49,0x7a}, {0x7f,0x08,0x08,0x08,0x7f},
    {0x41,0x41,0x7f,0x41,0x41}, {0x20,0x40,0x41,0x3f,0x01},
    {0x7f,0x08,0x14,0x22,0x41}, {0x7f,0x40,0x40,0x40,0x40},
    {0x7f,0x02,0x0c,0x02,0x7f}, {0x7f,0x04,0x08,0x10,0x7f},
    {0x3e,0x41,0x41,0x41,0x3e}, {0x7f,0x09,0x09,0x09,0x06},
    {0x3e,0x41,0x51,0x21,0x5e}, {0x7f,0x09,0x19,0x29,0x46},
    {0x46,0x49,0x49,0x49,0x31}, {0x01,0x01,0x7f,0x01,0x01},
    {0x3f,0x40,0x40,0x40,0x3f}, {0x1f,0x20,0x40,0x20,0x1f},
    {0x7f,0x20,0x18,0x20,0x7f}, {0x63,0x14,0x08,0x14,0x63},
    {0x03,0x04,0x78,0x04,0x03}, {0x61,0x51,0x49,0x45,0x43},
};
static const uint8_t digits[10][5] = {
    {0x3e,0x51,0x49,0x45,0x3e}, {0x00,0x42,0x7f,0x40,0x00},
    {0x42,0x61,0x51,0x49,0x46}, {0x21,0x41,0x45,0x4b,0x31},
    {0x18,0x14,0x12,0x7f,0x10}, {0x27,0x45,0x45,0x45,0x39},
    {0x3c,0x4a,0x49,0x49,0x30}, {0x01,0x71,0x09,0x05,0x03},
    {0x36,0x49,0x49,0x49,0x36}, {0x06,0x49,0x49,0x49,0x29},
};

static void glyph(int x, int y, char ch, uint16_t c) {
    const uint8_t *cols = 0;
    if (ch >= 'A' && ch <= 'Z') cols = letters[ch - 'A'];
    if (ch >= '0' && ch <= '9') cols = digits[ch - '0'];
    for (int cx = 0; cx < 5; ++cx) {
        uint8_t bits = cols ? cols[cx] : (ch == ':' ? 0x24 : (ch == '-' ? 0x08 : 0));
        for (int cy = 0; cy < 7; ++cy)
            if ((bits >> cy) & 1) evo4_fill(x + 2 * cx, y + 2 * cy, 2, 2, c);
    }
}

void evo4_text(int x, int y, const char *text, uint16_t c) {
    while (*text) { glyph(x, y, *text++, c); x += 12; }
}

void evo4_number(int x, int y, unsigned value, uint16_t c) {
    char buffer[11];
    int length = 0;
    do { buffer[length++] = (char)('0' + value % 10u); value /= 10u; } while (value);
    while (length) { glyph(x, y, buffer[--length], c); x += 12; }
}
