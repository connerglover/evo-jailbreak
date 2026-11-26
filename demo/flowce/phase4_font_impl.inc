// Compiled after the generated, pinned FlowCE ui_tr12 bitmap and glyph records.
// The records use byte offsets into packed two-bit row-major pixels.
static const uint16_t extra_cp[] = {
    0x03c0, 0x2212, 0x00b7, 0x03b8, 0x03a3, 0x00b1, 0x00d7, 0x221e,
    0x2192, 0x2264, 0x2265, 0x2260, 0x2248, 0x2026, 0x03bc, 0x03c3,
    0x03bb,
};

static unsigned codepoint(const unsigned char **s) {
    unsigned cp = *(*s)++;
    if (cp < 0x80) return cp;
    unsigned n = cp >= 0xf0 ? 3 : cp >= 0xe0 ? 2 : 1;
    cp &= 0x3f >> n;
    while (n-- && (**s & 0xc0) == 0x80) cp = (cp << 6) | (*(*s)++ & 0x3f);
    return cp;
}

static int code_of(unsigned cp) {
    if (cp < 0x80) return (int)cp;
    for (unsigned i = 0; i < sizeof(extra_cp) / sizeof(extra_cp[0]); ++i)
        if (extra_cp[i] == cp) return 0x80 + (int)i;
    return -1;
}

static uint16_t shade(uint16_t bg, uint16_t ink, unsigned level) {
    unsigned br = (bg >> 11) & 31u, bgc = (bg >> 5) & 63u, bb = bg & 31u;
    unsigned ir = (ink >> 11) & 31u, ig = (ink >> 5) & 63u, ib = ink & 31u;
    return (uint16_t)((((br * (3u - level) + ir * level) / 3u) << 11) |
                      (((bgc * (3u - level) + ig * level) / 3u) << 5) |
                      ((bb * (3u - level) + ib * level) / 3u));
}

static const evo4_glyph *find_glyph(int code) {
    if (code < 0) return 0;
    for (unsigned i = 0; i < sizeof(glyphs) / sizeof(glyphs[0]); ++i)
        if (glyphs[i].code == code) return &glyphs[i];
    return 0;
}

int evo4_flowce_width(const char *text, unsigned bytes) {
    int width = 0;
    const unsigned char *s = (const unsigned char *)text;
    const unsigned char *end = s + bytes;
    while (s < end && *s) {
        const evo4_glyph *g = find_glyph(code_of(codepoint(&s)));
        if (g) width += g->adv;
    }
    return width;
}

int evo4_flowce_text(int x, int baseline, const char *text,
                     uint16_t bg, uint16_t ink) {
    int start = x;
    const unsigned char *s = (const unsigned char *)text;
    while (*s) {
        const evo4_glyph *g = find_glyph(code_of(codepoint(&s)));
        if (!g) continue;
        for (unsigned y = 0; y < g->h; ++y) {
            int py = baseline + g->oy + (int)y;
            if (py < 0 || py >= EVO4_SCREEN_HEIGHT) continue;
            for (unsigned col = 0; col < g->w; ++col) {
                int px = x + g->ox + (int)col;
                if (px < 0 || px >= EVO4_SCREEN_WIDTH) continue;
                unsigned pixel = y * g->w + col;
                unsigned packed = bits[g->off + pixel / 4u];
                unsigned level = (packed >> (6u - 2u * (pixel & 3u))) & 3u;
                if (level) evo4_fill(px, py, 1, 1, shade(bg, ink, level));
            }
        }
        x += g->adv;
    }
    return x - start;
}
