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

static const uint8_t *carrier_data[MAX_PROGRAMS];
static uint32_t carrier_bytes[MAX_PROGRAMS];
static char carrier_names[MAX_PROGRAMS][9];
static uint32_t program_count;
static uint32_t selected;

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
    if (!program_count) draw_text(api, 20, 68, "NO OTHER PROGRAMS", 0xffffu);
    uint32_t first = selected - selected % 7u;
    for (uint32_t row = 0; row < 7u && first + row < program_count; ++row)
        draw_text(api, 24, (uint16_t)(48u + row * 24u),
                  carrier_names[first + row],
                  first + row == selected ? 0xffe0u : 0xffffu);
    draw_text(api, 12, 214, message ? message : "DOWN NEXT UP OPEN Y= EXIT", 0x07ffu);
}

static uint32_t load_program(void) {
    if (selected >= program_count) return 0;
    const uint8_t *data = carrier_data[selected];
    uint32_t length = carrier_bytes[selected];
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
    return (crc ^ 0xffffffffu) == ((const uint32_t *)CONTAINER)[6]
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
        draw_menu(api, 0);
        return EVO_PROGRAM_CONTINUE;
    }
    uint16_t key = evo_key_token(event);
    if (key == 0xe0c8u) return EVO_PROGRAM_EXIT;
    if (key == 0xe005u && program_count) {
        selected = (selected + 1u) % program_count;
        draw_menu(api, 0);
    } else if (key == 0xe004u && program_count) {
        uint32_t length = load_program();
        if (length > 1u) return length;
        draw_menu(api, "INVALID EVOP");
    }
    return EVO_PROGRAM_CONTINUE;
}
