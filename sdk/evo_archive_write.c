#include "evo_archive_write.h"

#include <stdint.h>

#define ARCHIVE_FLOOR 0x00680000u
#define ARCHIVE_TOP 0x00ffffd4u
#define ARCHIVE_MAGIC 0x23455432u
#define FLASH_WRITE ((uint32_t (*)(uint32_t, const void *, uint32_t))0x001038a9u)

/* Static scratch avoids a large callback stack frame. This helper is not
 * reentrant; the runner calls EVOP callbacks serially in the foreground. */
static uint32_t data_words[128];
static uint32_t header_words[11];

static void put32(uint8_t *destination, uint32_t value) {
    for (uint32_t at = 0; at < 4u; ++at)
        destination[at] = (uint8_t)(value >> (at * 8u));
}

static uint32_t matches(const volatile uint32_t *where,
                        const uint32_t *wanted, uint32_t count) {
    for (uint32_t at = 0; at < count; ++at)
        if (where[at] != wanted[at]) return 0;
    return 1;
}

static uint32_t prefix_or_erased(const volatile uint32_t *where,
                                 const uint32_t *wanted, uint32_t count,
                                 uint32_t *first_erased) {
    uint32_t first = 0;
    while (first < count && where[first] == wanted[first]) ++first;
    for (uint32_t at = first; at < count; ++at)
        if (where[at] != 0xffffffffu) return 0;
    *first_erased = first;
    return 1;
}

static uint32_t write_remainder(uint32_t target, const uint32_t *wanted,
                                uint32_t count, uint32_t first_erased) {
    if (first_erased < count &&
            !FLASH_WRITE(target + first_erased * 4u, wanted + first_erased,
                         (count - first_erased) * 4u)) return 0;
    return matches((const volatile uint32_t *)(uintptr_t)target, wanted, count);
}

int32_t evo_archive_append_python_experimental(const char *name,
                                                const uint8_t *source,
                                                uint32_t source_bytes) {
    if (!name || !source || !source_bytes || source_bytes > 256u)
        return EVO_ARCHIVE_INVALID;
    uint32_t name_bytes = 0;
    while (name_bytes < 9u && name[name_bytes]) {
        if (name[name_bytes] < 'A' || name[name_bytes] > 'Z')
            return EVO_ARCHIVE_INVALID;
        ++name_bytes;
    }
    if (!name_bytes || name_bytes > 8u) return EVO_ARCHIVE_INVALID;
    for (uint32_t at = 0; at < source_bytes; ++at) {
        if (!source[at] ||
                (source[at] == '\n' && (!at || source[at - 1u] != '\r')) ||
                (source[at] == '\r' &&
                 (at + 1u == source_bytes || source[at + 1u] != '\n')))
            return EVO_ARCHIVE_INVALID;
    }
    uint32_t data_bytes = 26u + name_bytes + source_bytes;
    if ((data_bytes & 3u) || data_bytes > sizeof(data_words))
        return EVO_ARCHIVE_INVALID;
    if (*(volatile uint32_t *)0x00382504u != 0xf0002500u ||
            *(volatile uint32_t *)0x00384a5cu != 0xb08db5f0u)
        return EVO_ARCHIVE_UNAVAILABLE;

    for (uint32_t at = 0; at < sizeof(data_words) / 4u; ++at)
        data_words[at] = 0;
    for (uint32_t at = 0; at < 11u; ++at) header_words[at] = 0;
    uint8_t *data = (uint8_t *)data_words;
    put32(data, 1u);
    put32(data + 4u, 0x1101u);
    put32(data + 8u, 0x113u);
    put32(data + 12u, data_bytes - 8u);
    put32(data + 16u, name_bytes);
    for (uint32_t at = 0; at < name_bytes; ++at)
        data[20u + at] = (uint8_t)name[at];
    put32(data + 21u + name_bytes, 0x02000000u | source_bytes);
    for (uint32_t at = 0; at < source_bytes; ++at)
        data[25u + name_bytes + at] = source[at];

    header_words[0] = ARCHIVE_MAGIC;
    header_words[1] = 255u;
    header_words[3] = 17u;
    header_words[4] = data_bytes;
    header_words[5] = 8u;
    header_words[6] = 2u * name_bytes;
    uint16_t *tokens = (uint16_t *)(header_words + 7u);
    for (uint32_t at = 0; at < name_bytes; ++at)
        tokens[at] = (uint16_t)(0xe800u + name[at] - 'A');

    uint32_t cursor = ARCHIVE_TOP;
    uint32_t free_header = 0;
    for (uint32_t index = 0; index < 2048u; ++index) {
        if (cursor < ARCHIVE_FLOOR + 44u) return EVO_ARCHIVE_UNAVAILABLE;
        const volatile uint32_t *header =
            (const volatile uint32_t *)(uintptr_t)cursor;
        if (header[0] == 0xffffffffu) {
            free_header = cursor;
            break;
        }
        if (header[0] != ARCHIVE_MAGIC) return EVO_ARCHIVE_UNAVAILABLE;
        uint32_t length = header[4];
        uint32_t padded = (length + 3u) & ~3u;
        if (!length || padded > cursor - ARCHIVE_FLOOR - 44u)
            return EVO_ARCHIVE_UNAVAILABLE;
        if (((const volatile uint8_t *)header)[4] == 255u &&
                matches(header + 7u, header_words + 7u, 4u)) {
            if (length == data_bytes &&
                    matches(header, header_words, 11u) &&
                    matches((const volatile uint32_t *)(uintptr_t)
                            (cursor - data_bytes), data_words, data_bytes / 4u))
                return EVO_ARCHIVE_ALREADY_PRESENT;
            return EVO_ARCHIVE_CONFLICT;
        }
        cursor -= padded + 44u;
    }
    if (!free_header ||
            free_header < ARCHIVE_FLOOR + data_bytes + 44u)
        return EVO_ARCHIVE_UNAVAILABLE;
    const volatile uint32_t *data_at =
        (const volatile uint32_t *)(uintptr_t)(free_header - data_bytes);
    const volatile uint32_t *header_at =
        (const volatile uint32_t *)(uintptr_t)free_header;
    uint32_t data_first = 0, tail_first = 0;
    if (!prefix_or_erased(data_at, data_words, data_bytes / 4u, &data_first) ||
            !prefix_or_erased(header_at + 1u, header_words + 1u, 10u,
                              &tail_first) ||
            (data_first != data_bytes / 4u && tail_first != 0u))
        return EVO_ARCHIVE_CONFLICT;
    if (!write_remainder(free_header - data_bytes, data_words,
                         data_bytes / 4u, data_first) ||
            !write_remainder(free_header + 4u, header_words + 1u,
                             10u, tail_first) ||
            !write_remainder(free_header, header_words, 1u, 0u))
        return EVO_ARCHIVE_FLASH_ERROR;
    return EVO_ARCHIVE_APPENDED;
}
