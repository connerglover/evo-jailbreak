#include <stdint.h>
#ifndef DYNAMIC_APPS
#include "home_shell_manifest.h"
#endif

/* Emulator prototype for OS 7.1.0.4421. A SmartPad event callback is linked
 * at 0x200ab000. The OS copies this 320x240 RGB565 drawing buffer to LCD. */
#define DRAW ((volatile uint16_t *)0x2006d800u)
#define SELECTED (*(volatile uint32_t *)0x2009c7b4u)
#define RESULT (*(volatile uint32_t *)0x2009c7b8u)
#define RESULT_VALID (*(volatile uint32_t *)0x2009c7bcu)
#define MARKER (*(volatile uint32_t *)0x2009c798u)

#ifdef DYNAMIC_APPS
typedef uint32_t (*app_entry)(void *, uint32_t, uint32_t);
typedef struct {
    char name[16];
    char description[16];
    uint32_t offset;
    uint32_t size;
} app_record;
typedef struct { uint32_t magic; uint32_t count; app_record apps[9]; } catalog_record;
#define CATALOG ((const catalog_record *)0x200abe80u)
#define APP_COUNT (CATALOG->count)
#define APP_NAME(i) (CATALOG->apps[i].name)
#define APP_DESC(i) (CATALOG->apps[i].description)
#else
#define APP_NAME(i) (app_names[i])
#define APP_CALL(i) (app_entries[i](0, 0, 0))
#endif

typedef int (*event_callback)(void *, void *);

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
    {0x36,0x49,0x49,0x49,0x36}, {0x06,0x49,0x49,0x29,0x1e},
};

static void fill(int x, int y, int w, int h, uint16_t color) {
    for (int row = y; row < y + h; ++row) {
        volatile uint16_t *p = DRAW + row * 320 + x;
        for (int col = 0; col < w; ++col) p[col] = color;
    }
}

static void glyph(int x, int y, char ch, uint16_t color) {
    const uint8_t *cols = 0;
    if (ch >= 'A' && ch <= 'Z') cols = letters[ch - 'A'];
    if (ch >= '0' && ch <= '9') cols = digits[ch - '0'];
    for (int cx = 0; cx < 5; ++cx) {
        uint8_t bits = cols ? cols[cx] : (ch == ':' ? 0x24 : 0);
        for (int cy = 0; cy < 7; ++cy) {
            if ((bits >> cy) & 1) fill(x + cx * 2, y + cy * 2, 2, 2, color);
        }
    }
}

static void label(int x, int y, const char *s, uint16_t color) {
    while (*s) {
        glyph(x, y, *s++, color);
        x += 12;
    }
}

#ifdef DYNAMIC_APPS
static void label_app(int x, int y, const char *s, uint16_t color) {
    for (int i = 0; i < 15 && s[i]; ++i) {
        glyph(x, y, s[i], color);
        x += 12;
    }
}

static uint32_t run_app(unsigned index) {
    const app_record *app = &CATALOG->apps[index];
    uint32_t size = app->size & 0xffffu;
    uint32_t offset = app->offset;
    if (offset < 0x400u || offset >= 0xe80u || size == 0u ||
        size > 0xe80u - offset)
        return 0;
    uint32_t checksum = 0;
    const uint8_t *code = (const uint8_t *)(0x200ab000u + offset);
    for (uint32_t i = 0; i < size; ++i) checksum += code[i];
    if ((checksum & 0xffffu) != (app->size >> 16)) return 0;
    return ((app_entry)((uintptr_t)code | 1u))(0, 0, 0);
}
#define APP_CALL(i) (run_app(i))
#endif

static void number(int x, int y, unsigned value, uint16_t color) {
    char reversed[10];
    int n = 0;
    do { reversed[n++] = '0' + value % 10; value /= 10; } while (value && n < 10);
    while (n) {
        glyph(x, y, reversed[--n], color);
        x += 12;
    }
}

static void render(void) {
    const uint16_t white = 0xffff, ink = 0x1082, blue = 0x0b1f;
    fill(0, 30, 320, 210, white);
#ifdef DYNAMIC_APPS
    label(8, 37, "EVO SHELL", ink);
    number(274, 37, APP_COUNT, blue);
#else
    label(8, 37, "NATIVE APPS", ink);
#endif
    fill(0, 59, 320, 1, 0xd69a);
    unsigned page = SELECTED / 3u * 3u;
    for (unsigned i = page; i < page + 3u && i < APP_COUNT; ++i) {
        int y = 72 + (int)(i - page) * 34;
        if (i == SELECTED) {
            fill(0, y - 5, 320, 29, 0xe73f);
            fill(0, y - 5, 4, 29, blue);
        }
#ifdef DYNAMIC_APPS
        fill(10, y - 2, 22, 21, i == SELECTED ? blue : ink);
        number(15, y + 1, i + 1u, white);
        label_app(42, y, APP_NAME(i), ink);
#else
        label(12, y, APP_NAME(i), ink);
#endif
    }
#ifdef DYNAMIC_APPS
    fill(0, 172, 320, 1, 0xd69a);
    label_app(8, 178, APP_DESC(SELECTED), ink);
    label(8, 196, "RESULT:", ink);
    if (RESULT_VALID == 1u) number(116, 196, RESULT, blue);
    if (RESULT_VALID == 2u) label(116, 196, "BAD RETURN", blue);
    fill(0, 214, 320, 1, 0xd69a);
    label(8, 220, "UP DOWN  ENTER RUN", blue);
#else
    fill(0, 174, 320, 1, 0xd69a);
    label(8, 184, "RESULT:", ink);
    if (RESULT_VALID == 1u) number(116, 184, RESULT, blue);
    if (RESULT_VALID == 2u) label(116, 184, "BAD RETURN", blue);
    fill(0, 208, 320, 1, 0xd69a);
    label(8, 218, "UP DOWN  ENTER RUN", blue);
#endif
}

__attribute__((section(".text.shell_event")))
int shell_event(uint8_t *event, void *out) {
    event_callback original = (event_callback)0x006743ddu;
#ifdef DYNAMIC_APPS
    if (CATALOG->magic != 0x31564f45u || APP_COUNT == 0u || APP_COUNT > 9u)
        return original(event, out);
#endif
    if (SELECTED >= APP_COUNT) SELECTED = 0;
    if (!event) return original(event, out);
    if (event[0] != 0) {
        int result = original(event, out);
        render();
        MARKER = 95;
        return result;
    }
    uint16_t key = (uint16_t)event[2] | ((uint16_t)event[3] << 8);
    if (key == 0xe0c8u) return original(event, out); /* SmartPad QUIT softkey */
    if (key == 0xe004u) SELECTED = (SELECTED + APP_COUNT - 1u) % APP_COUNT;
    if (key == 0xe005u) SELECTED = (SELECTED + 1u) % APP_COUNT;
    if (key == 0xe41cu) {
        uint32_t tagged = APP_CALL(SELECTED);
        RESULT_VALID = (tagged & 1u) ? 1u : 2u;
        RESULT = tagged >> 1;
    }
    render();
    MARKER = 95;
    return 0;
}
