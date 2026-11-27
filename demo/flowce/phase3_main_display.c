// Evo implementation of the legacy FlowCE screen calls used by main/console.
// The indexed framebuffer location is still an emulator trial address.
#include <stdint.h>
#include <string.h>
#include "ui_gfx.h"
#include "ui_font.h"
#include "ui_fontdata.h"

extern unsigned short *ui_host_palette(void);

int clip_ymin;

static unsigned char cube_index(unsigned short c) {
    const unsigned r = (c >> 11) & 31u;
    const unsigned g = (c >> 5) & 63u;
    const unsigned b = c & 31u;
    return (unsigned char)(((r >> 3) << 5) | ((g >> 3) << 2) | (b >> 3));
}

int convertcolor(int c) { return cube_index((unsigned short)c); }

void evo_flowce_display_init(void) {
    unsigned short *pal = ui_host_palette();
    for (unsigned i = 0; i < 128; ++i) {
        unsigned r = ((i >> 5) & 3u) * 31u / 3u;
        unsigned g = ((i >> 2) & 7u) * 31u / 7u;
        unsigned b = (i & 3u) * 31u / 3u;
        pal[i] = (unsigned short)((r << 10) | (g << 5) | b);
    }
    ui_set_theme(&ui_theme_paper);
}

unsigned char *evo_ui_indexed_framebuffer(void) { return ui_fb; }

void clear_screen(void) {
    ui_noclip();
    ui_fill(0, 0, UI_W, UI_H, ui_col(0, UC_BG));
}

void os_fill_rect(int x, int y, int w, int h, int c) {
    ui_fill(x, y, w, h, cube_index((unsigned short)c));
}

void os_set_pixel(int x, int y, int c) {
    ui_fill(x, y, 1, 1, cube_index((unsigned short)c));
}

int os_get_pixel(int x, int y) {
    if ((unsigned)x >= UI_W || (unsigned)y >= UI_H) return 0;
    unsigned c = ui_fb[y * UI_W + x] & 127u;
    unsigned r = ((c >> 5) & 3u) << 3;
    unsigned g = ((c >> 2) & 7u) << 3;
    unsigned b = (c & 3u) << 3;
    return (int)((r << 11) | (g << 5) | b);
}

static int legacy_text(const ui_face *face, int x, int y, int c, int bg,
                       const char *s, int fake) {
    if (!s) return x;
    int width = ui_text_width(face, s, -1);
    if (!fake) {
        unsigned char background = cube_index((unsigned short)bg);
        unsigned char foreground = cube_index((unsigned short)c);
        unsigned char shades[4] = {background, background,
                                   foreground, foreground};
        ui_draw_text(face, s, -1, x, y + 18 + face->asc, shades, 1);
    }
    return x + width;
}

int os_draw_string_small(int x, int y, int c, int bg, const char *s, int fake) {
    return legacy_text(&ui_tr10, x, y, c, bg, s, fake);
}

int os_draw_string_medium(int x, int y, int c, int bg, const char *s, int fake) {
    return legacy_text(&ui_mu14, x, y, c, bg, s, fake);
}

int os_draw_string(int x, int y, int c, int bg, const char *s, int fake) {
    return legacy_text(&ui_mu17, x, y, c, bg, s, fake);
}

void sync_screen(void) {
    unsigned short *pal = ui_host_palette();
    volatile uint16_t *draw = (volatile uint16_t *)0x2006d800u;
    for (unsigned i = 0; i < UI_W * UI_H; ++i) {
        unsigned c = pal[ui_fb[i]];
        unsigned r = (c >> 10) & 31u;
        unsigned g = (c >> 5) & 31u;
        unsigned b = c & 31u;
        draw[i] = (uint16_t)((r << 11) | (((g << 1) | (g >> 4)) << 5) | b);
    }
}
