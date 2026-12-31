/* Emulator-only EVOP completion callback for one pinned GCFIXC/EVRST layout.
 * Never package this research payload for physical transfer.
 */
#include "evo_program.h"

#define FLASH_WRITE ((uint32_t (*)(uint32_t, const void *, uint32_t))0x001038a9u)
#define ARCHIVE_TOP 0x00ffffd4u
#define ARCHIVE_FLOOR 0x00680000u

static const uint8_t expected_marker[56] = {
    1,0,0,0, 1,17,0,0, 19,1,0,0, 48,0,0,0,
    5,0,0,0, 'E','V','R','S','T',0, 25,0,0,2,
    '#',' ','E','V','R','S','T',' ','r','e','s','e','t',' ',
    'o','n','c','e',' ','0',' ',' ',' ','\r','\n',0
};

static uint32_t marker_shape(const volatile uint8_t *data) {
    for (uint32_t at = 0; at < sizeof(expected_marker); ++at) {
        if (at != 49u && data[at] != expected_marker[at]) return 0u;
    }
    return data[49] == '0' || data[49] == ' ';
}

static uint32_t hook_hash(const volatile uint8_t *data) {
    uint32_t hash = 0x811c9dc5u;
    for (uint32_t at = 0; at < 7168u; ++at) {
        hash ^= data[at];
        hash *= 0x01000193u;
    }
    return hash;
}

static volatile uint32_t *find_marker(void) {
    volatile uint32_t *marker = 0;
    volatile uint32_t *hook = 0;
    uint32_t cursor = ARCHIVE_TOP;
    uint32_t ended = 0;
    for (uint32_t count = 0; count < 128u; ++count) {
        if (cursor < ARCHIVE_FLOOR + 44u) return 0;
        volatile uint32_t *const header = (volatile uint32_t *)(uintptr_t)cursor;
        if (header[0] == 0xffffffffu) { ended = 1u; break; }
        if (header[0] != 0x23455432u) return 0;
        uint32_t size = header[4];
        if (!size || size > cursor - ARCHIVE_FLOOR - 44u) return 0;
        uint32_t padded = (size + 3u) & ~3u;
        if (padded < size || padded > cursor - ARCHIVE_FLOOR - 44u) return 0;
        if (((volatile uint8_t *)header)[4] == 255u && header[3] == 17u) {
            if (size == 56u && header[6] == 10u &&
                    header[7] == 0xe815e804u && header[8] == 0xe812e811u &&
                    header[9] == 0xe813u) {
                if (marker) return 0;
                marker = header;
            }
            if (size == 7168u && header[6] == 16u &&
                    header[7] == 0xe802e806u && header[8] == 0xe808e805u &&
                    header[9] == 0xe802e817u) {
                if (hook) return 0;
                hook = header;
            }
        }
        cursor -= padded + 44u;
    }
    if (!ended || !marker || !hook || (uint32_t)(uintptr_t)hook + 100u !=
            (uint32_t)(uintptr_t)marker) return 0;
    const volatile uint8_t *const marker_data =
        (const volatile uint8_t *)(uintptr_t)((uint32_t)(uintptr_t)marker - 56u);
    const volatile uint8_t *const hook_data =
        (const volatile uint8_t *)(uintptr_t)((uint32_t)(uintptr_t)hook - 7168u);
    if (!marker_shape(marker_data) || hook_hash(hook_data) != 0x4bbe2d83u)
        return 0;
    return (volatile uint32_t *)(uintptr_t)(marker_data + 48u);
}

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0]) {
        uint32_t ipsr;
        __asm__ volatile ("mrs %0, ipsr" : "=r" (ipsr));
        volatile uint32_t *const word = ipsr == 0u ? find_marker() : 0;
        uint16_t color = 0xf800u;
        if (word) {
            if (*word == 0x20202020u) {
                color = 0x07e0u; /* already complete */
            } else if (*word == 0x20203020u) {
                const uint32_t complete = 0x20202020u; /* one 1-to-0 bit */
                if (FLASH_WRITE((uint32_t)(uintptr_t)word, &complete, 4u) &&
                        *word == complete)
                    color = 0x07ffu;
            }
        }
        evo_fill_rect(api, 0u, 0u, api->width, api->height, color);
    } else if (evo_key_token(event) == 0xe0c8u) {
        return EVO_PROGRAM_EXIT;
    }
    return EVO_PROGRAM_CONTINUE;
}
