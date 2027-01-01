/* Guest-only boot decoder for two archived EVIC/1 icon records.
 * The caller has already copied fallback Home icons into RAM. Both runtime
 * icons are built in scratch RAM and committed together only after validation.
 */
#include <stdint.h>

#define ARCHIVE_TOP 0x00ffffd4u
#define ARCHIVE_FLOOR 0x00680000u
#define RAW ((volatile uint8_t *)0x20166000u)
#define PALETTE ((volatile uint16_t *)0x20166300u)
#define ICON0 ((volatile uint8_t *)0x20165000u)
#define ICON1 ((volatile uint8_t *)0x20165800u)
#define META ((volatile uint16_t *)0x20164800u)
#define TEMP_META ((volatile uint16_t *)0x20164820u)

#ifndef EVIC_FALLBACK_FIRST_CORNER
#define EVIC_FALLBACK_FIRST_CORNER 0x182d
#endif
#ifndef EVIC_FALLBACK_FIRST_SELECTED
#define EVIC_FALLBACK_FIRST_SELECTED 0x07ff
#endif
#ifndef EVIC_FALLBACK_FIRST_IDLE
#define EVIC_FALLBACK_FIRST_IDLE 0x035a
#endif
#ifndef EVIC_FALLBACK_FIRST_OFFSET
#define EVIC_FALLBACK_FIRST_OFFSET 12
#endif
#ifndef EVIC_FALLBACK_SECOND_CORNER
#define EVIC_FALLBACK_SECOND_CORNER 0x182d
#endif
#ifndef EVIC_FALLBACK_SECOND_SELECTED
#define EVIC_FALLBACK_SECOND_SELECTED 0x07e0
#endif
#ifndef EVIC_FALLBACK_SECOND_IDLE
#define EVIC_FALLBACK_SECOND_IDLE 0x03e0
#endif
#ifndef EVIC_FALLBACK_SECOND_OFFSET
#define EVIC_FALLBACK_SECOND_OFFSET 12
#endif

static inline __attribute__((always_inline)) uint32_t rd32(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}
static inline __attribute__((always_inline)) uint16_t rd16(const uint8_t *p) {
    return (uint16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8));
}
static inline __attribute__((always_inline)) void wr16(volatile uint8_t *p,
                                                         uint16_t value) {
    p[0] = (uint8_t)value;
    p[1] = (uint8_t)(value >> 8);
}
static inline __attribute__((always_inline)) uint32_t crc32(const volatile uint8_t *p,
                                                              uint32_t count) {
    uint32_t crc = 0xffffffffu;
    for (uint32_t i = 0; i < count; ++i) {
        crc ^= p[i];
        for (uint32_t bit = 0; bit < 8u; ++bit)
            crc = (crc >> 1) ^ ((crc & 1u) ? 0xedb88320u : 0u);
    }
    return crc ^ 0xffffffffu;
}
static inline __attribute__((always_inline)) uint16_t selected_at(uint32_t pixel) {
    uint32_t at = 12u + pixel * 2u;
    return (uint16_t)((uint16_t)RAW[at] | ((uint16_t)RAW[at + 1u] << 8));
}
static inline __attribute__((always_inline)) uint16_t idle_at(uint32_t pixel) {
    uint32_t at = 300u + pixel * 2u;
    return (uint16_t)((uint16_t)RAW[at] | ((uint16_t)RAW[at + 1u] << 8));
}

/* Home can redraw its stock tiles after the boot hook has installed custom
 * icon buffers. The SysTick provider calls this only when a corner differs.
 * Repaint the two validated RAM RLE assets directly into the Home framebuffer. */
static void repaint_home(void) {
    uint16_t focus = *(volatile uint16_t *)0x200e6504u;
    for (uint32_t slot = 0u; slot < 2u; ++slot) {
        volatile uint8_t *asset = slot ? (volatile uint8_t *)0x20163800u :
                                  (volatile uint8_t *)0x20163000u;
        uint32_t count = (uint32_t)asset[8] | ((uint32_t)asset[9] << 8);
        if (asset[0] != 2u || asset[2] != 64u || asset[4] != 64u ||
                !count || count > 256u) return;
        uint16_t selected = META[slot * 4u + 1u];
        uint16_t idle = META[slot * 4u + 2u];
        uint32_t active = focus == 16u + slot;
        volatile uint16_t *row = (volatile uint16_t *)(uintptr_t)
            (slot ? 0x20087a3au : 0x200879aeu);
        uint32_t pixel = 0u, at = 10u + 2u * count;
        while (pixel < 4096u && at + 1u < 2048u) {
            uint32_t run = asset[at] ? (uint32_t)asset[at] - 126u : 1u;
            uint32_t index = asset[at + 1u];
            if (!run || run > 129u || index >= count || pixel + run > 4096u)
                return;
            uint32_t palette_at = 10u + 2u * index;
            uint16_t color = (uint16_t)((uint16_t)asset[palette_at] |
                                        ((uint16_t)asset[palette_at + 1u] << 8));
            if (!active && color == selected) color = idle;
            for (uint32_t k = 0u; k < run; ++k) {
                row[pixel & 63u] = color;
                if ((++pixel & 63u) == 0u) row += 320u;
            }
            at += 2u;
        }
    }
}

int evo_entry(uint32_t mode) {
    if (mode) { repaint_home(); return 0; }
    /* A rejected or absent EVIC pair retains the source-built icon pair. */
    META[0] = EVIC_FALLBACK_FIRST_CORNER;
    META[1] = EVIC_FALLBACK_FIRST_SELECTED;
    META[2] = EVIC_FALLBACK_FIRST_IDLE;
    META[3] = EVIC_FALLBACK_FIRST_OFFSET;
    META[4] = EVIC_FALLBACK_SECOND_CORNER;
    META[5] = EVIC_FALLBACK_SECOND_SELECTED;
    META[6] = EVIC_FALLBACK_SECOND_IDLE;
    META[7] = EVIC_FALLBACK_SECOND_OFFSET;

    const uint8_t *icon_data[2] = {0, 0};
    uint32_t icon_length[2] = {0, 0};
    uint32_t cursor = ARCHIVE_TOP;
    uint32_t ended = 0;
    /* Each valid record moves cursor down at least 48 bytes. The address
     * bound also permits icon lookup after a large archived installer. */
    while (cursor >= ARCHIVE_FLOOR) {
        const uint8_t *header = (const uint8_t *)(uintptr_t)cursor;
        uint32_t magic = rd32(header);
        if (magic == 0xffffffffu) { ended = 1u; break; }
        if (magic != 0x23455432u || (header[4] != 0u && header[4] != 255u))
            return 0;
        uint32_t length = rd32(header + 16u);
        uint32_t padded = (length + 3u) & ~3u;
        if (!length || length > 0x980000u || padded + 44u > cursor - ARCHIVE_FLOOR)
            return 0;
        const uint8_t *data = (const uint8_t *)(uintptr_t)(cursor - padded);
        uint32_t slot = 2u;
        if (rd32(header + 24u) == 12u &&
                rd32(header + 32u) == 0xe802e808u &&
                rd32(header + 36u) == 0xe80de80eu &&
                rd32(header + 40u) == 0u) {
            uint32_t first = rd32(header + 28u);
            if (first == 0xe813e802u) slot = 0u; /* CTICON */
            if (first == 0xe80fe806u) slot = 1u; /* GPICON */
        }
        if (header[4] == 255u && slot != 2u) {
            /* Match the Archive name before checking data. A malformed active
             * duplicate must not be silently skipped in favor of another. */
            if (icon_data[slot] || rd32(header + 12u) != 17u ||
                    length < 32u || length > 2048u ||
                    rd32(data + 0u) != 1u || rd32(data + 4u) != 0x1101u ||
                    rd32(data + 8u) != 0x113u || rd32(data + 16u) != 6u ||
                    data[26] != 0u || data[length - 1u] != 0u)
                return 0;
            uint32_t name = rd32(data + 20u);
            uint16_t tail = rd16(data + 24u);
            if ((slot == 0u && name != 0x43495443u) ||
                    (slot == 1u && name != 0x43495047u) || tail != 0x4e4fu ||
                    rd32(data + 12u) != length - 8u)
                return 0;
            icon_data[slot] = data;
            icon_length[slot] = length;
        }
        cursor -= padded + 44u;
    }
    if (!ended || !icon_data[0] || !icon_data[1]) return 0;

    for (uint32_t slot = 0; slot < 2u; ++slot) {
        const uint8_t *data = icon_data[slot];
        uint32_t length = icon_length[slot];
        uint32_t tag = rd32(data + 27u);
        uint32_t source_length = tag & 0x00ffffffu;
        if ((tag >> 24) != 2u || source_length + 32u != length ||
                source_length < 7u) return 0;
        const uint8_t *source = data + 31u;
        if (source[0] != '#' || source[1] != 'E' || source[2] != 'V' ||
                source[3] != 'I' || source[4] != 'C' || source[5] != '1' ||
                source[6] != '\n') return 0;
        uint32_t bytes = 0u, high = 16u;
        for (uint32_t at = 7u; at < source_length; ++at) {
            uint8_t ch = source[at];
            uint32_t digit;
            if (ch >= '0' && ch <= '9') digit = ch - '0';
            else if (ch >= 'a' && ch <= 'f') digit = ch - 'a' + 10u;
            else if (ch == '#' || ch == '\r' || ch == '\n') continue;
            else return 0;
            if (high == 16u) high = digit;
            else {
                if (bytes >= 588u) return 0;
                RAW[bytes++] = (uint8_t)((high << 4) | digit);
                high = 16u;
            }
        }
        if (bytes != 588u || high != 16u ||
                RAW[0] != 'E' || RAW[1] != 'V' || RAW[2] != 'I' || RAW[3] != 'C' ||
                RAW[4] != 1u || RAW[5] != 12u || RAW[6] != 12u || RAW[7] != 0u ||
                crc32(RAW + 12u, 576u) !=
                    ((uint32_t)RAW[8] | ((uint32_t)RAW[9] << 8) |
                     ((uint32_t)RAW[10] << 16) | ((uint32_t)RAW[11] << 24)))
            return 0;

        uint16_t corner = selected_at(0u), selected = 0u, idle = 0u;
        uint32_t changed = 0u;
        if (corner != idle_at(0u)) return 0;
        for (uint32_t at = 0; at < 144u; ++at) {
            uint16_t a = selected_at(at), b = idle_at(at);
            if (a != b) {
                if (!changed) { selected = a; idle = b; }
                else if (a != selected || b != idle) return 0;
                ++changed;
            }
        }
        if (!changed || selected == idle || selected == corner || idle == corner)
            return 0;

        uint32_t palette_count = 0u;
        for (uint32_t pixel = 0; pixel < 4096u; ++pixel) {
            uint32_t y = pixel >> 6, x = pixel & 63u;
            uint16_t color = selected_at(((y * 12u) >> 6) * 12u +
                                         ((x * 12u) >> 6));
            uint32_t at = 0;
            while (at < palette_count && PALETTE[at] != color) ++at;
            if (at == palette_count) {
                if (palette_count >= 256u) return 0;
                PALETTE[palette_count++] = color;
            }
        }
        uint32_t accent = 0u;
        while (accent < palette_count && PALETTE[accent] != selected) ++accent;
        if (accent == palette_count) return 0;
        volatile uint8_t *out = slot ? ICON1 : ICON0;
        for (uint32_t at = 0; at < 2048u; ++at) out[at] = 0xffu;
        wr16(out + 0u, 2u); wr16(out + 2u, 64u);
        wr16(out + 4u, 64u); wr16(out + 6u, 0u);
        wr16(out + 8u, (uint16_t)palette_count);
        for (uint32_t at = 0; at < palette_count; ++at)
            wr16(out + 10u + 2u * at, PALETTE[at]);
        uint32_t write = 10u + palette_count * 2u;
        uint32_t pixel = 0u;
        while (pixel < 4096u) {
            uint32_t y = pixel >> 6, x = pixel & 63u;
            uint16_t color = selected_at(((y * 12u) >> 6) * 12u +
                                         ((x * 12u) >> 6));
            uint32_t index = 0u;
            while (index < palette_count && PALETTE[index] != color) ++index;
            if (index == palette_count) return 0;
            uint32_t run = 1u;
            while (run < 129u && pixel + run < 4096u) {
                uint32_t next = pixel + run;
                uint32_t ny = next >> 6, nx = next & 63u;
                uint16_t next_color = selected_at(((ny * 12u) >> 6) * 12u +
                                                  ((nx * 12u) >> 6));
                if (next_color != color) break;
                ++run;
            }
            if (write + 2u > 2048u) return 0;
            out[write++] = (uint8_t)(run == 1u ? 0u : run + 126u);
            out[write++] = (uint8_t)index;
            pixel += run;
        }
        TEMP_META[slot * 4u + 0u] = corner;
        TEMP_META[slot * 4u + 1u] = selected;
        TEMP_META[slot * 4u + 2u] = idle;
        TEMP_META[slot * 4u + 3u] = (uint16_t)(10u + 2u * accent);
    }
    for (uint32_t at = 0; at < 2048u; ++at) {
        ((volatile uint8_t *)0x20163000u)[at] = ICON0[at];
        ((volatile uint8_t *)0x20163800u)[at] = ICON1[at];
    }
    for (uint32_t at = 0; at < 8u; ++at) META[at] = TEMP_META[at];
    return 1;
}
