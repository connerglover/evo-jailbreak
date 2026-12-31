/* EVOP menu carrier: Down selects another archived program; Up opens it.
 * Y= returns Home. A runner with menu preference keeps EVOMENU selected
 * after later program transfers.
 * The selected program replaces this image in the runner's normal RAM slot.
 */
#include "evo_program.h"

#define ARCHIVE_TOP 0x00ffffd4u
#define ARCHIVE_FLOOR 0x00680000u
#define CONTAINER ((uint8_t *)0x20168000u)
#define TRAMPOLINE ((volatile uint8_t *)0x20162000u)
#define LAUNCH_EVENT ((volatile uint8_t *)0x20162100u)
#define MAX_PROGRAMS 64u
#define REGISTRY_BYTES (12u + MAX_PROGRAMS * 40u)
#define ICON_BYTES (12u + 2u * 12u * 12u * 2u)

static const uint8_t *carrier_data[MAX_PROGRAMS];
static uint32_t carrier_bytes[MAX_PROGRAMS];
static char carrier_names[MAX_PROGRAMS][9];
static uint32_t program_count;
static uint32_t selected;
static uint8_t registry_bytes[REGISTRY_BYTES];
static uint8_t icon_bytes[ICON_BYTES];
static uint8_t visible_map[MAX_PROGRAMS];
static char visible_titles[MAX_PROGRAMS][17];
static char visible_icons[MAX_PROGRAMS][9];
static uint16_t visible_selected_colors[MAX_PROGRAMS];
static uint16_t visible_idle_colors[MAX_PROGRAMS];
static uint32_t visible_crcs[MAX_PROGRAMS];
static uint32_t visible_count;
static uint32_t registry_present;
static uint32_t registry_bad;

extern const uint8_t evop_trampoline_start[];
extern const uint8_t evop_trampoline_end[];

/* This entry wrapper restores the runner's stack and return address before
 * branching to the RAM trampoline. The trampoline may then overwrite this
 * entire image and tail-call the selected program.
 */
__attribute__((naked)) int32_t evo_entry(const evo_program_api_v1 *api,
                                          const uint8_t *event, void *out) {
    (void)api; (void)event; (void)out;
    __asm__ volatile(
        "push {r0-r4,lr}\n"
        "bl evop_menu_handler\n"
        "cmp r0,#1\n"
        "bhi 1f\n"
        "ldr r4,[sp,#16]\n"
        "add sp,#20\n"
        "pop {pc}\n"
        "1:\n"
        "mov r3,r0\n"
        "ldr r0,[sp,#0]\n"
        "ldr r1,[sp,#4]\n"
        "ldr r2,[sp,#8]\n"
        "ldr r4,[sp,#16]\n"
        "ldr.w lr,[sp,#20]\n"
        "add sp,#24\n"
        "movw r12,#0x2001\n"
        "movt r12,#0x2016\n"
        "bx r12\n"
    );
}

/* Copied into 0x20162000 before use. r0-r2 are the normal EVOP callback
 * arguments; r3 is the validated target image length. The source buffer
 * and destination cannot overlap, including at the 32 KiB size limit.
 */
__attribute__((naked, used, noinline, section(".text.evop_trampoline")))
static void evop_trampoline(void) {
    __asm__ volatile(
        ".global evop_trampoline_start\n"
        "evop_trampoline_start:\n"
        "push {r0-r2,r4-r7,lr}\n"
        "movw r4,#0x8020\n"
        "movt r4,#0x2016\n"
        "movw r5,#0x3000\n"
        "movt r5,#0x2017\n"
        "mov r7,r3\n"
        "1:\n"
        "ldrb r6,[r4],#1\n"
        "strb r6,[r5],#1\n"
        "subs r7,#1\n"
        "bne 1b\n"
        "dsb sy\n"
        "isb sy\n"
        "pop {r0-r2,r4-r7,lr}\n"
        "movw r1,#0x2100\n"
        "movt r1,#0x2016\n"
        "movw r12,#0x3001\n"
        "movt r12,#0x2017\n"
        "bx r12\n"
        ".global evop_trampoline_end\n"
        "evop_trampoline_end:\n"
    );
}

static uint32_t name_from_header(const uint16_t *tokens, char *name) {
    uint32_t length = 0;
    for (uint32_t at = 0; at < 9; ++at) name[at] = 0;
    for (uint32_t at = 0; at < 8; ++at) {
        uint16_t token = tokens[at];
        if (token == 0) break;
        if (token >= 0xe800u && token <= 0xe819u)
            name[length++] = (char)('A' + token - 0xe800u);
        else if (token >= 0xe401u && token <= 0xe40au)
            name[length++] = (char)('0' + token - 0xe401u);
        else if (token == 0xe400u)
            name[length++] = '_';
        else return 0;
    }
    name[length] = 0;
    return length;
}

static uint32_t is_menu_name(const char *name) {
    const char expected[] = "EVOMENU";
    for (uint32_t at = 0; at < sizeof(expected); ++at)
        if (name[at] != expected[at]) return 0;
    return 1;
}

static void find_programs(void) {
    program_count = 0;
    selected = 0;
    uint32_t cursor = ARCHIVE_TOP;
    for (uint32_t index = 0; index < 2048 && cursor >= ARCHIVE_FLOOR + 44u; ++index) {
        const uint32_t *header = (const uint32_t *)(uintptr_t)cursor;
        if (header[0] != 0x23455432u) break;
        uint32_t length = header[4];
        if (!length || length > cursor - ARCHIVE_FLOOR) break;
        uint32_t padded = (length + 3u) & ~3u;
        if (padded > cursor - ARCHIVE_FLOOR) break;
        uint32_t start = cursor - padded;
        const uint8_t *data = (const uint8_t *)(uintptr_t)start;
        uint32_t marker = length >= 32u ? 24u + data[16] : 0u;
        char name[9];
        uint32_t name_length = name_from_header((const uint16_t *)(uintptr_t)(cursor + 28u), name);
        if (((const uint8_t *)header)[4] == 255u && header[3] == 17u &&
                name_length && !is_menu_name(name) &&
                length >= marker + 8u && data[16] >= 1u && data[16] <= 8u &&
                data[marker] == 2u && data[marker + 1u] == '#' &&
                data[marker + 2u] == 'E' && data[marker + 3u] == 'V' &&
                data[marker + 4u] == 'O' && data[marker + 5u] == 'P' &&
                data[marker + 6u] == '1') {
            if (program_count == MAX_PROGRAMS) {
                for (uint32_t at = 1; at < MAX_PROGRAMS; ++at) {
                    carrier_data[at - 1u] = carrier_data[at];
                    carrier_bytes[at - 1u] = carrier_bytes[at];
                    for (uint32_t letter = 0; letter < 9; ++letter)
                        carrier_names[at - 1u][letter] = carrier_names[at][letter];
                }
                --program_count;
            }
            carrier_data[program_count] = data;
            carrier_bytes[program_count] = length;
            for (uint32_t letter = 0; letter < 9; ++letter)
                carrier_names[program_count][letter] = name[letter];
            ++program_count;
        }
        if (start < ARCHIVE_FLOOR + 44u) break;
        cursor = start - 44u;
    }
    visible_count = program_count;
    for (uint32_t at = 0; at < program_count; ++at) visible_map[at] = (uint8_t)at;
}

static uint32_t read16(const uint8_t *data) {
    return (uint32_t)data[0] | ((uint32_t)data[1] << 8);
}

static uint32_t read32(const uint8_t *data) {
    return read16(data) | (read16(data + 2u) << 16);
}

static uint32_t crc32_bytes(const uint8_t *data, uint32_t length) {
    uint32_t crc = 0xffffffffu;
    for (uint32_t at = 0; at < length; ++at) {
        crc ^= data[at];
        for (uint32_t bit = 0; bit < 8u; ++bit)
            crc = (crc >> 1) ^ ((crc & 1u) ? 0xedb88320u : 0u);
    }
    return crc ^ 0xffffffffu;
}

/* An icon is a comment-only Archive script with two 12x12 RGB565 bitmaps.
 * Decode into one bounded scratch buffer on each draw, after Archive lookup.
 * No pointer into Archive survives GC or Reset RAM.
 */
static uint32_t load_icon(const char *name) {
    const uint8_t *data = 0;
    uint32_t type = 0;
    int32_t size = evo_archive_locate(name, &data, &type);
    if (size < 0 || type != 17u || size < 48 || size > 2048) return 0;
    uint32_t marker = 24u + data[16];
    const char prefix[] = "#EVIC1\n";
    if (data[16] < 1u || data[16] > 8u || marker + 9u >= (uint32_t)size ||
            data[marker] != 2u) return 0;
    for (uint32_t at = 0; at < 7u; ++at)
        if (data[marker + 1u + at] != (uint8_t)prefix[at]) return 0;
    if (data[marker + 8u] != '#') return 0;
    uint32_t copied = 0, high = 16u;
    for (uint32_t at = marker + 9u; at < (uint32_t)size; ++at) {
        uint8_t ch = data[at];
        uint32_t digit;
        if (ch >= '0' && ch <= '9') digit = ch - '0';
        else if (ch >= 'a' && ch <= 'f') digit = ch - 'a' + 10u;
        else if (ch == '#' || ch == '\r' || ch == '\n' ||
                 (ch == 0u && at + 1u == (uint32_t)size)) continue;
        else return 0;
        if (high == 16u) high = digit;
        else {
            if (copied == ICON_BYTES) return 0;
            icon_bytes[copied++] = (uint8_t)((high << 4) | digit);
            high = 16u;
        }
    }
    return copied == ICON_BYTES && high == 16u &&
           read32(icon_bytes) == 0x43495645u && icon_bytes[4] == 1u &&
           icon_bytes[5] == 12u && icon_bytes[6] == 12u &&
           icon_bytes[7] == 0u &&
           crc32_bytes(icon_bytes + 12u, ICON_BYTES - 12u) ==
               read32(icon_bytes + 8u);
}

static uint32_t draw_icon(const evo_program_api_v1 *api, uint32_t visible,
                          uint16_t y) {
    if (!api || !api->framebuffer || api->width < 36u ||
            api->height < (uint32_t)y + 12u || !api->stride ||
            !load_icon(visible_icons[visible])) return 0;
    uint32_t image = selected == visible ? 12u : 12u + 288u;
    for (uint32_t row = 0; row < 12u; ++row)
        for (uint32_t col = 0; col < 12u; ++col)
            api->framebuffer[((uint32_t)y + row) * api->stride + 24u + col] =
                (uint16_t)read16(icon_bytes + image + 2u * (row * 12u + col));
    return 1;
}

static uint32_t valid_name(const uint8_t *data, uint32_t max) {
    uint32_t ended = 0, length = 0;
    for (uint32_t at = 0; at < max; ++at) {
        uint8_t ch = data[at];
        if (!ch) ended = 1;
        else if (ended || !((ch >= 'A' && ch <= 'Z') ||
                            (at && ch >= '0' && ch <= '9') ||
                            (at && ch == '_'))) return 0;
        else ++length;
    }
    return length;
}

static uint32_t valid_title(const uint8_t *data) {
    uint32_t ended = 0, length = 0;
    for (uint32_t at = 0; at < 16u; ++at) {
        uint8_t ch = data[at];
        if (!ch) ended = 1;
        else if (ended || !((ch >= 'A' && ch <= 'Z') ||
                            (ch >= '0' && ch <= '9') || ch == ' ' ||
                            ch == '_' || ch == '-')) return 0;
        else ++length;
    }
    return length;
}

/* EVOREG is a separate Archive Python variable. Its fixed-width entries bind
 * unchanged EVOP/1 carriers to titles and future icon asset names. A malformed
 * present registry disables selection rather than silently using stale names.
 */
static int32_t load_registry(void) {
    const uint8_t *data = 0;
    uint32_t type = 0;
    int32_t size = evo_archive_locate("EVOREG", &data, &type);
    if (size == EVO_PROGRAM_UNAVAILABLE) return 0;
    if (size < 0 || type != 17u || size < 40 || size > 8000) return -1;
    uint32_t marker = 24u + data[16];
    const char prefix[] = "#EVREG1\n";
    if (data[16] < 1u || data[16] > 8u || marker + 9u >= (uint32_t)size ||
            data[marker] != 2u) return -1;
    for (uint32_t at = 0; at < 8u; ++at)
        if (data[marker + 1u + at] != (uint8_t)prefix[at]) return -1;
    uint32_t copied = 0, high = 16u;
    for (uint32_t at = marker + 9u; at < (uint32_t)size; ++at) {
        uint8_t ch = data[at];
        uint32_t digit;
        if (ch >= '0' && ch <= '9') digit = ch - '0';
        else if (ch >= 'a' && ch <= 'f') digit = ch - 'a' + 10u;
        else if (ch == '#' || ch == '\r' || ch == '\n' ||
                 (ch == 0u && at + 1u == (uint32_t)size)) continue;
        else return -1;
        if (high == 16u) high = digit;
        else {
            if (copied == REGISTRY_BYTES) return -1;
            registry_bytes[copied++] = (uint8_t)((high << 4) | digit);
            high = 16u;
        }
    }
    if (copied < 12u || high != 16u ||
            read32(registry_bytes) != 0x47525645u ||
            read16(registry_bytes + 4u) != 1u) return -1;
    uint32_t count = read16(registry_bytes + 6u);
    if (!count || count > MAX_PROGRAMS || copied != 12u + count * 40u)
        return -1;
    uint32_t crc = 0xffffffffu;
    for (uint32_t at = 12u; at < copied; ++at) {
        crc ^= registry_bytes[at];
        for (uint32_t bit = 0; bit < 8u; ++bit)
            crc = (crc >> 1) ^ ((crc & 1u) ? 0xedb88320u : 0u);
    }
    if ((crc ^ 0xffffffffu) != read32(registry_bytes + 8u)) return -1;
    visible_count = 0;
    for (uint32_t row = 0; row < count; ++row) {
        const uint8_t *item = registry_bytes + 12u + row * 40u;
        uint32_t name_length = valid_name(item, 8u);
        if (!name_length || !valid_title(item + 8u) ||
                !valid_name(item + 24u, 8u) ||
                read16(item + 32u) == read16(item + 34u)) return -1;
        for (uint32_t earlier = 0; earlier < row; ++earlier) {
            const uint8_t *prior = registry_bytes + 12u + earlier * 40u;
            uint32_t same = 1u;
            for (uint32_t at = 0; at < 8u; ++at) same &= item[at] == prior[at];
            if (same) return -1;
        }
        for (uint32_t candidate = 0; candidate < program_count; ++candidate) {
            uint32_t same = 1u;
            for (uint32_t at = 0; at < name_length; ++at)
                same &= item[at] == (uint8_t)carrier_names[candidate][at];
            same &= carrier_names[candidate][name_length] == 0;
            if (!same) continue;
            uint32_t index = visible_count++;
            visible_map[index] = (uint8_t)candidate;
            for (uint32_t at = 0; at < 16u; ++at)
                visible_titles[index][at] = (char)item[8u + at];
            visible_titles[index][16] = 0;
            for (uint32_t at = 0; at < 8u; ++at)
                visible_icons[index][at] = (char)item[24u + at];
            visible_icons[index][8] = 0;
            visible_selected_colors[index] = (uint16_t)read16(item + 32u);
            visible_idle_colors[index] = (uint16_t)read16(item + 34u);
            visible_crcs[index] = read32(item + 36u);
            break;
        }
    }
    return 1;
}

static void draw_text(const evo_program_api_v1 *api, uint16_t x, uint16_t y,
                      const char *value, uint16_t color) {
    uint32_t length = 0;
    while (length < 40u && value[length]) ++length;
    evo_draw_text_n(api, x, y, value, length, 2, color, 0x0014u, 0);
}

static void draw_menu(const evo_program_api_v1 *api, const char *message) {
    evo_fill_rect(api, 0, 0, api->width, api->height, 0x0014u);
    draw_text(api, 20, 14, "EVOP PROGRAMS", 0xffffu);
    if (!visible_count) draw_text(api, 20, 68,
                                  registry_bad ? "INVALID REGISTRY" :
                                  registry_present ? "NO REGISTERED PROGRAMS" :
                                  "NO OTHER PROGRAMS", 0xffffu);
    uint32_t first = selected - selected % 7u;
    for (uint32_t row = 0; row < 7u && first + row < visible_count; ++row) {
        uint32_t at = first + row;
        if (registry_present) {
            if (!draw_icon(api, at, (uint16_t)(50u + row * 24u)))
                evo_fill_rect(api, 24, (uint16_t)(50u + row * 24u), 12, 12,
                              at == selected ? visible_selected_colors[at] :
                                               visible_idle_colors[at]);
            draw_text(api, 48, (uint16_t)(48u + row * 24u),
                      visible_titles[at], at == selected ? 0xffe0u : 0xffffu);
        } else {
            draw_text(api, 24, (uint16_t)(48u + row * 24u),
                      carrier_names[visible_map[at]],
                      at == selected ? 0xffe0u : 0xffffu);
        }
    }
    draw_text(api, 12, 214, message ? message : "DOWN NEXT UP OPEN Y= EXIT", 0x07ffu);
}

static uint32_t load_program(void) {
    if (selected >= visible_count) return 0;
    uint32_t index = visible_map[selected];
    const uint8_t *data = carrier_data[index];
    uint32_t length = carrier_bytes[index];
    uint32_t marker = 24u + data[16];
    uint32_t copied = 0, wanted = 32, high = 16;
    for (uint32_t at = marker + 7u; at < length && copied < wanted; ++at) {
        uint8_t value = data[at];
        uint32_t digit;
        if (value >= '0' && value <= '9') digit = value - '0';
        else if (value >= 'a' && value <= 'f') digit = value - 'a' + 10u;
        else if (value == '#' || value == '\r' || value == '\n') continue;
        else return 0;
        if (high == 16u) high = digit;
        else {
            CONTAINER[copied++] = (uint8_t)((high << 4) | digit);
            high = 16;
            if (copied == 32u) {
                const uint32_t *prefix = (const uint32_t *)CONTAINER;
                if (prefix[0] != 0x504f5645u || prefix[1] != 1u ||
                        prefix[2] != 32u || prefix[3] < 2u ||
                        prefix[3] > 32768u || (prefix[3] & 1u) ||
                        prefix[4] != 0u || prefix[5] != 0u || prefix[7] != 0u)
                    return 0;
                wanted = 32u + prefix[3];
            }
        }
    }
    if (copied != wanted || high != 16u || wanted == 32u) return 0;
    uint32_t crc = 0xffffffffu;
    for (uint32_t at = 32; at < wanted; ++at) {
        crc ^= CONTAINER[at];
        for (uint32_t bit = 0; bit < 8; ++bit)
            crc = (crc >> 1) ^ ((crc & 1u) ? 0xedb88320u : 0u);
    }
    uint32_t checked = crc ^ 0xffffffffu;
    return checked == ((const uint32_t *)CONTAINER)[6] &&
           (!registry_present || checked == visible_crcs[selected])
        ? wanted - 32u : 0u;
}

uint32_t evop_menu_handler(const evo_program_api_v1 *api,
                           const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1) || !event)
        return EVO_PROGRAM_EXIT;
    if (event[0]) {
        uint32_t size = (uint32_t)(evop_trampoline_end - evop_trampoline_start);
        if (size == 0u || size > 256u) return EVO_PROGRAM_EXIT;
        for (uint32_t at = 0; at < size; ++at)
            TRAMPOLINE[at] = evop_trampoline_start[at];
        for (uint32_t at = 0; at < 32; ++at) LAUNCH_EVENT[at] = event[at];
        __asm__ volatile("dsb sy\nisb sy" ::: "memory");
        find_programs();
        int32_t registry = load_registry();
        registry_present = registry == 1;
        registry_bad = registry < 0;
        if (registry_bad) visible_count = 0;
#ifdef EVO_HOME18_GUEST
        /* Guest-only index-0 alias experiment. SysTick captured the Home
         * selection before the OS cleared its grid on App launch. Consume
         * one of exactly two registered rows, or refuse to dispatch.
         */
        uint32_t origin = *(volatile uint32_t *)0x2014050cu;
        *(volatile uint32_t *)0x2014050cu = 0u;
#ifdef EVO_AUTO_EVCOMP_GUEST
        /* The one-use Reset RAM helper selects the first Home tile. Route
         * that launch to the exact installer carrier while EVRST is armed;
         * the carrier itself checks the checkpoint and hook fingerprint. */
        {
            uint32_t hook_header = *(volatile uint32_t *)0x2014063cu;
            if (hook_header >= ARCHIVE_FLOOR + 44u &&
                    *(volatile uint8_t *)(uintptr_t)(hook_header + 93u) == '0') {
                uint32_t match = MAX_PROGRAMS;
                for (uint32_t at = 0; at < program_count; ++at) {
                    const char *name = carrier_names[at];
                    if (name[0] == 'E' && name[1] == 'V' &&
                            name[2] == 'C' && name[3] == 'O' &&
                            name[4] == 'M' && name[5] == 'P' && !name[6]) {
                        if (match != MAX_PROGRAMS) return EVO_PROGRAM_EXIT;
                        match = at;
                    }
                }
                if (match == MAX_PROGRAMS) return EVO_PROGRAM_EXIT;
                visible_map[0] = (uint8_t)match;
                visible_count = 1u;
                selected = 0u;
                /* EVCOMP is intentionally absent from the two-row user
                 * registry. Keep the EVOP container CRC check, but do not
                 * compare it with the unrelated first user row's CRC. */
                registry_present = 0;
                uint32_t length = load_program();
                if (length > 1u) {
                    *(volatile uint32_t *)0x20140510u = 0x484f4d45u;
                    return length;
                }
                return EVO_PROGRAM_EXIT;
            }
        }
#endif
        if (origin == 16u || origin == 17u) {
            if (!registry_present || visible_count != 2u) return EVO_PROGRAM_EXIT;
            selected = origin - 16u;
            uint32_t length = load_program();
            if (length > 1u) {
                *(volatile uint32_t *)0x20140510u = 0x484f4d45u;
                return length;
            }
            return EVO_PROGRAM_EXIT;
        }
#endif
        draw_menu(api, 0);
        return EVO_PROGRAM_CONTINUE;
    }
    uint16_t key = evo_key_token(event);
    if (key == 0xe0c8u) return EVO_PROGRAM_EXIT;
    if (key == 0xe005u && visible_count) {
        selected = (selected + 1u) % visible_count;
        draw_menu(api, 0);
    } else if (key == 0xe004u && visible_count) {
        uint32_t length = load_program();
        if (length > 1u) return length;
        draw_menu(api, "INVALID EVOP");
    }
    return EVO_PROGRAM_CONTINUE;
}
