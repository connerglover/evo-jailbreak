#include "evo_archive_write.h"

#include <stdint.h>

#define ARCHIVE_FLOOR 0x00680000u
#define ARCHIVE_TOP 0x00ffffd4u
#define ARCHIVE_MAGIC 0x23455432u
#define FLASH_WRITE ((uint32_t (*)(uint32_t, const void *, uint32_t))0x001038a9u)

static uint32_t read32(const volatile uint8_t *where) {
    return (uint32_t)where[0] | ((uint32_t)where[1] << 8) |
           ((uint32_t)where[2] << 16) | ((uint32_t)where[3] << 24);
}

static uint32_t valid_input(const char *name, const uint8_t *source,
                            uint32_t source_bytes, uint32_t *name_bytes) {
    if (!name || !source || !source_bytes || source_bytes > 576u) return 0;
    uint32_t count = 0;
    while (count < 9u && name[count]) {
        if (name[count] < 'A' || name[count] > 'Z') return 0;
        ++count;
    }
    if (!count || count > 8u || ((26u + count + source_bytes) & 3u)) return 0;
    for (uint32_t at = 0; at < source_bytes; ++at)
        if (!source[at] ||
                (source[at] == '\n' && (!at || source[at - 1u] != '\r')) ||
                (source[at] == '\r' &&
                 (at + 1u == source_bytes || source[at + 1u] != '\n')))
            return 0;
    *name_bytes = count;
    return 1;
}

static uint32_t named(const volatile uint16_t *tokens,
                      const char *name, uint32_t name_bytes) {
    for (uint32_t at = 0; at < 8u; ++at) {
        uint16_t expected = at < name_bytes
            ? (uint16_t)(0xe800u + name[at] - 'A') : 0u;
        if (tokens[at] != expected) return 0;
    }
    return 1;
}

static uint32_t exact(const volatile uint32_t *header, uint32_t cursor,
                      const char *name, uint32_t name_bytes,
                      const uint8_t *source, uint32_t source_bytes) {
    uint32_t data_bytes = 26u + name_bytes + source_bytes;
    if (header[0] != ARCHIVE_MAGIC || header[1] != 255u ||
            header[2] != 0u || header[3] != 17u ||
            header[4] != data_bytes || header[5] != 8u ||
            header[6] != 2u * name_bytes ||
            !named((const volatile uint16_t *)(uintptr_t)(cursor + 28u),
                   name, name_bytes)) return 0;
    const volatile uint8_t *data =
        (const volatile uint8_t *)(uintptr_t)(cursor - data_bytes);
    if (read32(data) != 1u || read32(data + 4u) != 0x1101u ||
            read32(data + 8u) != 0x113u ||
            read32(data + 12u) != data_bytes - 8u ||
            read32(data + 16u) != name_bytes ||
            data[20u + name_bytes] != 0u ||
            read32(data + 21u + name_bytes) != (0x02000000u | source_bytes) ||
            data[data_bytes - 1u] != 0u) return 0;
    for (uint32_t at = 0; at < name_bytes; ++at)
        if (data[20u + at] != (uint8_t)name[at]) return 0;
    for (uint32_t at = 0; at < source_bytes; ++at)
        if (data[25u + name_bytes + at] != source[at]) return 0;
    return 1;
}

/* Return 1 for exactly one active matching record, 0 for absent, or negative
 * for a conflicting name or malformed Archive chain. */
static int32_t find_exact(const char *name, uint32_t name_bytes,
                          const uint8_t *source, uint32_t source_bytes,
                          uint32_t *header_out) {
    uint32_t cursor = ARCHIVE_TOP;
    uint32_t found = 0;
    for (uint32_t index = 0; index < 2048u; ++index) {
        if (cursor < ARCHIVE_FLOOR + 44u) return EVO_ARCHIVE_UNAVAILABLE;
        const volatile uint32_t *header =
            (const volatile uint32_t *)(uintptr_t)cursor;
        if (header[0] == 0xffffffffu) return found ? 1 : 0;
        if (header[0] != ARCHIVE_MAGIC) return EVO_ARCHIVE_UNAVAILABLE;
        uint32_t length = header[4];
        uint32_t padded = (length + 3u) & ~3u;
        if (!length || padded > cursor - ARCHIVE_FLOOR - 44u)
            return EVO_ARCHIVE_UNAVAILABLE;
        uint8_t status = ((const volatile uint8_t *)header)[4];
        if (status != 0u && status != 255u) return EVO_ARCHIVE_UNAVAILABLE;
        if (status == 255u &&
                named((const volatile uint16_t *)(uintptr_t)(cursor + 28u),
                      name, name_bytes)) {
            if (found || !exact(header, cursor, name, name_bytes,
                                 source, source_bytes))
                return EVO_ARCHIVE_CONFLICT;
            found = cursor;
            *header_out = cursor;
        }
        cursor -= padded + 44u;
    }
    return EVO_ARCHIVE_UNAVAILABLE;
}

int32_t evo_archive_replace_python_experimental(
    const char *old_name, const uint8_t *old_source, uint32_t old_bytes,
    const char *new_name, const uint8_t *new_source, uint32_t new_bytes) {
    uint32_t old_name_bytes = 0, new_name_bytes = 0;
    if (!valid_input(old_name, old_source, old_bytes, &old_name_bytes) ||
            !valid_input(new_name, new_source, new_bytes, &new_name_bytes))
        return EVO_ARCHIVE_INVALID;
    if (old_name_bytes == new_name_bytes) {
        uint32_t same = 1;
        for (uint32_t at = 0; at < old_name_bytes; ++at)
            same &= old_name[at] == new_name[at];
        if (same) return EVO_ARCHIVE_INVALID;
    }
    if (*(volatile uint32_t *)0x00382504u != 0xf0002500u ||
            *(volatile uint32_t *)0x00384a5cu != 0xb08db5f0u)
        return EVO_ARCHIVE_UNAVAILABLE;
    uint32_t old_header = 0, new_header = 0;
    int32_t old_found = find_exact(old_name, old_name_bytes, old_source,
                                   old_bytes, &old_header);
    if (old_found < 0) return old_found;
    int32_t new_found = find_exact(new_name, new_name_bytes, new_source,
                                   new_bytes, &new_header);
    if (new_found < 0) return new_found;
    if (!old_found)
        return new_found ? EVO_ARCHIVE_ALREADY_PRESENT : EVO_ARCHIVE_UNAVAILABLE;
    if (!new_found) {
        int32_t appended = evo_archive_append_python_experimental(
            new_name, new_source, new_bytes);
        if (appended < 0) return appended;
        new_found = find_exact(new_name, new_name_bytes, new_source,
                               new_bytes, &new_header);
        if (new_found != 1) return EVO_ARCHIVE_FLASH_ERROR;
    }
    old_found = find_exact(old_name, old_name_bytes, old_source,
                           old_bytes, &old_header);
    if (old_found != 1) return EVO_ARCHIVE_CONFLICT;
    const volatile uint32_t *old =
        (const volatile uint32_t *)(uintptr_t)old_header;
    if (!exact(old, old_header, old_name, old_name_bytes,
               old_source, old_bytes)) return EVO_ARCHIVE_CONFLICT;
    uint32_t retired = old[1] & ~255u;
    if (!FLASH_WRITE(old_header + 4u, &retired, 4u) ||
            ((const volatile uint8_t *)old)[4] != 0u)
        return EVO_ARCHIVE_FLASH_ERROR;
    return EVO_ARCHIVE_APPENDED;
}
