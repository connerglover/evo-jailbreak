/* Emulator prototype: prefer EVOMENU, otherwise dispatch the newest carrier.
 * The persistent Home registration and transfer lifecycle are built separately.
 */
#define EVO_PROGRAM_NO_ENTRY
#include "evo_program.h"

#define RUNNER_STATE ((volatile uint32_t *)0x20161000u)
#define RUNNER_API ((evo_program_api_v1 *)0x20161100u)
#define RUNNER_CONTAINER ((uint8_t *)0x20168000u)
#define RUNNER_EXEC ((uint8_t *)0x20173000u)
#define ARCHIVE_TOP 0x00ffffd4u
#define ARCHIVE_FLOOR 0x00680000u

int evo_entry(const uint8_t *event, void *out) {
    if (!event) return 0;
    if (event[0]) {
#ifdef EVO_HOME18_GUEST
        /* The OS delivers a second launch event after Home tears down its
         * screen. The guest menu has already loaded the selected carrier.
         * Forward that event once to the loaded image so its initial drawing
         * survives Home's final redraw. This path is not in hardware builds.
         */
        volatile uint32_t *pending = (volatile uint32_t *)0x20140510u;
        if (RUNNER_STATE[0] == 1u && *pending == 0x484f4d45u) {
            *pending = 0u;
            int (*loaded)(const evo_program_api_v1 *, const uint8_t *, void *) =
                (int (*)(const evo_program_api_v1 *, const uint8_t *, void *))
                (uintptr_t)(0x20173000u | 1u);
            int result = loaded(RUNNER_API, event, out);
            if (result == EVO_PROGRAM_CONTINUE) return 0;
            RUNNER_STATE[0] = 0;
            if (out) *(volatile uint16_t *)out = 0xec07u;
            return 1;
        }
        *pending = 0u;
#endif
        RUNNER_STATE[0] = 0;
        uint32_t record = ARCHIVE_TOP;
        uint32_t found = 0;
        for (uint32_t index = 0; index < 2048 &&
                                 record >= ARCHIVE_FLOOR + 44u; ++index) {
            const uint32_t *header = (const uint32_t *)(uintptr_t)record;
            if (header[0] != 0x23455432u) break;
            uint32_t length = header[4];
            if (!length || length > record - ARCHIVE_FLOOR) break;
            uint32_t padded = (length + 3u) & ~3u;
            if (padded > record - ARCHIVE_FLOOR) break;
            uint32_t start = record - padded;
            const uint8_t *data = (const uint8_t *)(uintptr_t)start;
            uint32_t marker = length >= 32u ? 24u + data[16] : 0u;
            if (length >= 32u && ((const uint8_t *)header)[4] == 255u &&
                    data[16] >= 1u && data[16] <= 8u &&
                    length >= marker + 8u && data[marker] == 2u &&
                    data[marker + 1u] == '#' &&
                    data[marker + 2u] == 'E' && data[marker + 3u] == 'V' &&
                    data[marker + 4u] == 'O' && data[marker + 5u] == 'P' &&
                    data[marker + 6u] == '1') {
                uint32_t copied = 0;
                uint32_t high = 16;
                uint32_t wanted = 32;
                for (uint32_t at = marker + 7u; at < length && copied < wanted; ++at) {
                    uint8_t value = data[at];
                    uint32_t digit;
                    if (value >= '0' && value <= '9') digit = value - '0';
                    else if (value >= 'a' && value <= 'f') digit = value - 'a' + 10u;
                    else if (value == '#' || value == '\r' || value == '\n') continue;
                    else { copied = 0; break; }
                    if (high == 16) high = digit;
                    else {
                        RUNNER_CONTAINER[copied++] = (uint8_t)((high << 4) | digit);
                        high = 16;
                        if (copied == 32) {
                            const uint32_t *prefix = (const uint32_t *)RUNNER_CONTAINER;
                            if (prefix[0] != 0x504f5645u ||
                                    prefix[1] != 1u || prefix[2] != 32u ||
                                    prefix[3] == 0u || prefix[3] > 32768u ||
                                    (prefix[3] & 1u) || prefix[4] != 0u ||
                                    prefix[5] != 0u || prefix[7] != 0u) {
                                copied = 0;
                                break;
                            }
                            wanted = 32u + prefix[3];
                        }
                    }
                }
                if (copied == wanted && high == 16 && wanted > 32) {
                    const uint32_t *prefix = (const uint32_t *)RUNNER_CONTAINER;
                    uint32_t crc = 0xffffffffu;
                    for (uint32_t at = 32; at < wanted; ++at) {
                        crc ^= RUNNER_CONTAINER[at];
                        for (uint32_t bit = 0; bit < 8; ++bit)
                            crc = (crc >> 1) ^ ((crc & 1u) ? 0xedb88320u : 0u);
                    }
                    if ((crc ^ 0xffffffffu) == prefix[6]) {
                        for (uint32_t at = 0; at < prefix[3]; ++at)
                            RUNNER_EXEC[at] = RUNNER_CONTAINER[32u + at];
                        found = 1;
                        const uint32_t *name = (const uint32_t *)(uintptr_t)(record + 28u);
                        if (header[3] == 17u &&
                                name[0] == 0xe815e804u &&
                                name[1] == 0xe80ce80eu &&
                                name[2] == 0xe80de804u &&
                                name[3] == 0x0000e814u)
                            break;
                    }
                }
            }
            record = start - 44u;
        }
        if (!found) {
            RUNNER_STATE[0] = 2;
            int (*fallback)(const uint8_t *, void *) =
                (int (*)(const uint8_t *, void *))
                (uintptr_t)*(volatile uint32_t *)0x20140650u;
            return fallback(event, out);
        }
        evo_program_api_v1 *api = RUNNER_API;
        api->magic = EVO_PROGRAM_API_MAGIC;
        api->size = sizeof(*api);
        api->framebuffer = (volatile uint16_t *)0x2006d800u;
        api->width = 320;
        api->height = 240;
        api->stride = 320;
        api->reserved = 0;
        api->ticks = (uint32_t (*)(void))(uintptr_t)0x201405c1u;
        api->read_var = 0;
        api->write_var = 0;
        RUNNER_STATE[0] = 1;
        int (*program)(const evo_program_api_v1 *, const uint8_t *, void *) =
            (int (*)(const evo_program_api_v1 *, const uint8_t *, void *))
            (uintptr_t)(0x20173000u | 1u);
        int result = program(api, event, out);
        if (result == EVO_PROGRAM_CONTINUE) return 0;
        RUNNER_STATE[0] = 0;
        if (out) *(volatile uint16_t *)out = 0xec07u;
        return 1;
    }
    if (RUNNER_STATE[0] == 2) {
        int (*fallback)(const uint8_t *, void *) =
            (int (*)(const uint8_t *, void *))
            (uintptr_t)*(volatile uint32_t *)0x20140650u;
        return fallback(event, out);
    }
    if (RUNNER_STATE[0] == 1) {
        int (*program)(const evo_program_api_v1 *, const uint8_t *, void *) =
            (int (*)(const evo_program_api_v1 *, const uint8_t *, void *))
            (uintptr_t)(0x20173000u | 1u);
        int result = program(RUNNER_API, event, out);
        if (result == EVO_PROGRAM_CONTINUE) return 0;
        RUNNER_STATE[0] = 0;
    } else if (evo_key_token(event) != 0xe0c8u) {
        return 0;
    }
    if (out) *(volatile uint16_t *)out = 0xec07u;
    return 1;
}
