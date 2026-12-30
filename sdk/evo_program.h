#ifndef EVO_PROGRAM_H
#define EVO_PROGRAM_H

#include <stddef.h>
#include <stdint.h>

/* EVOP ABI 1. The runner owns the API table and all memory it points to.
 * Programs enter at offset zero. Linked images target RAM 0x20173000;
 * the final container has no runtime relocations. Linked writable globals
 * are copied from the image at each launch and persist between callbacks.
 */
#define EVO_PROGRAM_ABI 1u
#define EVO_PROGRAM_API_MAGIC 0x31415045u /* "EPA1" little endian */
#define EVO_INLINE static inline __attribute__((always_inline))

enum evo_program_result {
    EVO_PROGRAM_CONTINUE = 0,
    EVO_PROGRAM_EXIT = 1,
    EVO_PROGRAM_BAD_ARGUMENT = -1,
    EVO_PROGRAM_UNAVAILABLE = -2,
};

typedef struct evo_program_api_v1 {
    uint32_t magic;
    uint32_t size;
    volatile uint16_t *framebuffer;
    uint16_t width;
    uint16_t height;
    uint16_t stride;
    uint16_t reserved;
    uint32_t (*ticks)(void);
    /* Optional variable services. NULL means this runner does not provide it. */
    int32_t (*read_var)(const char *name, void *data, uint32_t capacity);
    int32_t (*write_var)(const char *name, const void *data, uint32_t size);
} evo_program_api_v1;

/* event points to the OS callback event. event[0] is nonzero at launch;
 * event[2..3] contain the little-endian key token for later key events.
 * The runner forwards out only while the program is active.
 */
#ifndef EVO_PROGRAM_NO_ENTRY
int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out);
#endif

EVO_INLINE uint16_t evo_key_token(const uint8_t *event) {
    return event ? (uint16_t)((uint16_t)event[2] | ((uint16_t)event[3] << 8)) : 0;
}

EVO_INLINE uint32_t evo_ticks(const evo_program_api_v1 *api) {
    return api && api->ticks ? api->ticks() : 0;
}

EVO_INLINE int32_t evo_read_var(const evo_program_api_v1 *api,
                                   const char *name, void *data, uint32_t capacity) {
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < offsetof(evo_program_api_v1, read_var) +
                        sizeof(api->read_var) || !api->read_var)
        return EVO_PROGRAM_UNAVAILABLE;
    return api->read_var(name, data, capacity);
}

EVO_INLINE int32_t evo_write_var(const evo_program_api_v1 *api,
                                    const char *name, const void *data, uint32_t size) {
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < offsetof(evo_program_api_v1, write_var) +
                        sizeof(api->write_var) || !api->write_var)
        return EVO_PROGRAM_UNAVAILABLE;
    return api->write_var(name, data, size);
}

/* Internal read-only Archive lookup for OS 7.1.0.4421. Pointers returned by
 * this helper are valid only during the current callback; GarbageCollect can
 * relocate Archive records before the next callback.
 */
EVO_INLINE int32_t evo_archive_locate(const char *name,
                                      const uint8_t **data_out,
                                      uint32_t *type_out) {
    if (!name || !data_out) return EVO_PROGRAM_BAD_ARGUMENT;
    uint32_t name_length = 0;
    while (name_length <= 8 && name[name_length]) {
        char letter = name[name_length];
        if (!((letter >= 'A' && letter <= 'Z') ||
              (name_length && letter >= '0' && letter <= '9') ||
              (name_length && letter == '_')))
            return EVO_PROGRAM_BAD_ARGUMENT;
        ++name_length;
    }
    if (!name_length || name_length > 8) return EVO_PROGRAM_BAD_ARGUMENT;
    uint32_t cursor = 0x00ffffd4u;
    for (uint32_t index = 0; index < 2048 &&
                             cursor >= 0x00680000u + 44u; ++index) {
        const uint32_t *header = (const uint32_t *)(uintptr_t)cursor;
        if (header[0] != 0x23455432u) break;
        uint32_t length = header[4];
        uint32_t padded = (length + 3u) & ~3u;
        if (!length || length > cursor - 0x00680000u ||
                padded > cursor - 0x00680000u) break;
        uint32_t start = cursor - padded;
        const uint8_t *data = (const uint8_t *)(uintptr_t)start;
        /* Archive names are eight 16-bit OS tokens in the record header.
         * The payload has a different layout for each variable type. */
        const uint16_t *tokens = (const uint16_t *)(uintptr_t)(cursor + 28u);
        uint32_t same = 1;
        for (uint32_t at = 0; at < 8; ++at) {
            uint16_t expected = 0;
            if (at < name_length) {
                char letter = name[at];
                expected = letter >= 'A' && letter <= 'Z'
                    ? (uint16_t)(0xe800u + (uint8_t)letter - 'A')
                    : letter >= '0' && letter <= '9'
                    ? (uint16_t)(0xe401u + (uint8_t)letter - '0')
                    : 0xe400u;
            }
            same &= (tokens[at] == expected);
        }
        if (((const uint8_t *)header)[4] == 255u && same) {
            *data_out = data;
            if (type_out) *type_out = header[3];
            return (int32_t)length;
        }
        cursor = start - 44u;
    }
    return EVO_PROGRAM_UNAVAILABLE;
}

/* All offsets include the Archive variable's raw type-specific data header.
 * The record's type is the OS type ID, not an EVOP container type.
 */
EVO_INLINE int32_t evo_archive_info(const char *name, uint32_t *type_out) {
    const uint8_t *data;
    return evo_archive_locate(name, &data, type_out);
}

typedef struct evo_archive_record {
    uint32_t type_id;
    uint32_t raw_size;
    char name[9];
} evo_archive_record;

/* Enumerate active Archive records with names representable as uppercase
 * ASCII, digits, and underscores. Index zero is the highest-address record.
 * Return 1 for a record, UNAVAILABLE after the last one, or BAD_ARGUMENT.
 * Restart enumeration after GarbageCollect because Archive order can change.
 */
EVO_INLINE int32_t evo_archive_record_at(uint32_t wanted,
                                         evo_archive_record *out) {
    if (!out || wanted >= 2048u) return EVO_PROGRAM_BAD_ARGUMENT;
    uint32_t cursor = 0x00ffffd4u;
    uint32_t found = 0;
    for (uint32_t index = 0; index < 2048u &&
                             cursor >= 0x00680000u + 44u; ++index) {
        const uint32_t *header = (const uint32_t *)(uintptr_t)cursor;
        if (header[0] != 0x23455432u) break;
        uint32_t length = header[4];
        if (!length || length > cursor - 0x00680000u) break;
        uint32_t padded = (length + 3u) & ~3u;
        if (padded > cursor - 0x00680000u) break;
        uint32_t start = cursor - padded;
        if (((const uint8_t *)header)[4] == 255u) {
            const uint16_t *tokens = (const uint16_t *)(uintptr_t)(cursor + 28u);
            char candidate_name[9];
            uint32_t size = 0;
            uint32_t valid = 1;
            for (uint32_t at = 0; at < 8u; ++at) {
                uint16_t token = tokens[at];
                if (!token) {
                    for (uint32_t tail = at + 1u; tail < 8u; ++tail)
                        if (tokens[tail]) valid = 0;
                    break;
                }
                if (token >= 0xe800u && token <= 0xe819u)
                    candidate_name[size++] = (char)('A' + token - 0xe800u);
                else if (at && token >= 0xe401u && token <= 0xe40au)
                    candidate_name[size++] = (char)('0' + token - 0xe401u);
                else if (at && token == 0xe400u)
                    candidate_name[size++] = '_';
                else {
                    valid = 0;
                    break;
                }
            }
            if (valid && size) {
                if (found++ == wanted) {
                    out->type_id = header[3];
                    out->raw_size = length;
                    for (uint32_t at = 0; at < size; ++at)
                        out->name[at] = candidate_name[at];
                    out->name[size] = 0;
                    return 1;
                }
            }
        }
        cursor = start - 44u;
    }
    return EVO_PROGRAM_UNAVAILABLE;
}

/* Read at most capacity bytes from one active Archive variable. At or beyond
 * the end of the record, return zero. A zero-byte read accepts a null buffer.
 * This helper never allocates or writes flash.
 */
EVO_INLINE int32_t evo_archive_read_at(const char *name, uint32_t offset,
                                       void *destination, uint32_t capacity) {
    if (!destination && capacity) return EVO_PROGRAM_BAD_ARGUMENT;
    const uint8_t *data;
    int32_t size = evo_archive_locate(name, &data, 0);
    if (size < 0) return size;
    if (offset >= (uint32_t)size || !capacity) return 0;
    uint32_t count = (uint32_t)size - offset;
    if (count > capacity) count = capacity;
    uint8_t *out = (uint8_t *)destination;
    for (uint32_t at = 0; at < count; ++at) out[at] = data[offset + at];
    return (int32_t)count;
}

/* Copy a complete variable. Return BAD_ARGUMENT when capacity is too small;
 * the destination is left unchanged in that case.
 */
EVO_INLINE int32_t evo_archive_read_raw(const char *name, void *destination,
                                        uint32_t capacity) {
    if (!destination) return EVO_PROGRAM_BAD_ARGUMENT;
    const uint8_t *data;
    int32_t size = evo_archive_locate(name, &data, 0);
    if (size < 0) return size;
    if ((uint32_t)size > capacity) return EVO_PROGRAM_BAD_ARGUMENT;
    uint8_t *out = (uint8_t *)destination;
    for (uint32_t at = 0; at < (uint32_t)size; ++at) out[at] = data[at];
    return size;
}

/* Internal live OS object-table lookup for the pinned 7.1.0.4421 layout.
 * Returns the address of a table slot or a negative EVO_PROGRAM result.
 * The caller must validate the type-specific body before reading it.
 */
EVO_INLINE int32_t evo_ram_object_slot(const char *name, uint32_t max_name,
                                       uint16_t prefix, uint32_t kind,
                                       uint32_t format, uint32_t *length_out) {
    if (!name || !length_out || !max_name || max_name > 8u ||
            max_name + (prefix != 0u) > 8u)
        return EVO_PROGRAM_BAD_ARGUMENT;
    volatile uint16_t wanted[8];
    for (uint32_t at = 0; at < 8u; ++at) wanted[at] = 0u;
    if (prefix) wanted[0] = prefix;
    uint32_t name_length = 0;
    while (name_length < max_name && name[name_length]) {
        char letter = name[name_length];
        uint16_t token;
        if (letter >= 'A' && letter <= 'Z')
            token = (uint16_t)(0xe800u + letter - 'A');
        else if (name_length && letter >= '0' && letter <= '9')
            token = (uint16_t)(0xe401u + letter - '0');
        else if (name_length && letter == '_')
            token = 0xe400u;
        else
            return EVO_PROGRAM_BAD_ARGUMENT;
        wanted[name_length + (prefix != 0u)] = token;
        ++name_length;
    }
    if (!name_length || (name_length == max_name && name[max_name]))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (*(volatile uint32_t *)0x00382504u != 0xf0002500u ||
            *(volatile uint32_t *)0x00384a5cu != 0xb08db5f0u)
        return EVO_PROGRAM_UNAVAILABLE;
    uint32_t manager_at = *(volatile uint32_t *)0x00392aa0u;
    if (manager_at < 0x20000000u || manager_at > 0x2017ffc0u ||
            (manager_at & 3u)) return EVO_PROGRAM_UNAVAILABLE;
    const volatile uint32_t *manager =
        (const volatile uint32_t *)(uintptr_t)manager_at;
    uint32_t start = manager[12], end = manager[11];
    if (start < 0x20100004u || end > 0x20180000u || start >= end ||
            end - start > 4096u || ((start | end) & 3u))
        return EVO_PROGRAM_UNAVAILABLE;
    uint32_t match = 0;
    for (uint32_t slot = start + 4u; slot < end; slot += 4u) {
        uint32_t meta_at = *(volatile uint32_t *)(uintptr_t)slot;
        if (meta_at < 0x20100000u || meta_at > 0x2017ffd0u ||
                (meta_at & 3u)) continue;
        const volatile uint32_t *meta =
            (const volatile uint32_t *)(uintptr_t)meta_at;
        if (meta[0] != kind || meta[1] != 0u || meta[2] != format ||
                meta[4] != slot - 4u) continue;
        const volatile uint16_t *tokens =
            (const volatile uint16_t *)(uintptr_t)(meta_at + 24u);
        uint32_t same = 1;
        for (uint32_t at = 0; at < 8u; ++at)
            same &= tokens[at] == wanted[at];
        if (same) {
            if (match) return EVO_PROGRAM_UNAVAILABLE;
            match = slot;
        }
    }
    if (!match) return EVO_PROGRAM_UNAVAILABLE;
    *length_out = name_length;
    return (int32_t)match;
}

/* Read the source of one type-15 Python variable currently in RAM on
 * OS 7.1.0.4421. This follows the OS's live object table; it does not scan
 * stale heap copies. A null destination with zero capacity queries the
 * source length. Missing, archived, or malformed objects return UNAVAILABLE.
 * The result is valid only during this callback because the OS moves RAM
 * objects. This is not the general read_var service and never writes RAM.
 */
EVO_INLINE int32_t evo_ram_python_source(const char *name, void *destination,
                                         uint32_t capacity) {
    if (!destination && capacity) return EVO_PROGRAM_BAD_ARGUMENT;
    uint32_t name_length = 0;
    int32_t slot = evo_ram_object_slot(name, 8u, 0u, 0x1111u, 0x701u,
                                       &name_length);
    if (slot < 0) return slot;
    uint32_t body_at = *(volatile uint32_t *)(uintptr_t)((uint32_t)slot - 4u);
    if (body_at < 0x20100000u || body_at > 0x2017ffe0u ||
            (body_at & 3u)) return EVO_PROGRAM_UNAVAILABLE;
    const volatile uint32_t *words =
        (const volatile uint32_t *)(uintptr_t)body_at;
    uint32_t raw_size = words[1], source_start = 17u + name_length;
    if (words[0] != 0x113u || words[2] != name_length ||
            raw_size < source_start + 1u || raw_size > 0x20180000u - body_at)
        return EVO_PROGRAM_UNAVAILABLE;
    const volatile uint8_t *body =
        (const volatile uint8_t *)(uintptr_t)body_at;
    for (uint32_t at = 0; at < name_length; ++at)
        if (body[12u + at] != (uint8_t)name[at])
            return EVO_PROGRAM_UNAVAILABLE;
    if (body[12u + name_length] != 0u ||
            body[16u + name_length] != 2u || body[raw_size - 1u] != 0u)
        return EVO_PROGRAM_UNAVAILABLE;
    uint32_t source_size = (uint32_t)body[13u + name_length] |
                           ((uint32_t)body[14u + name_length] << 8);
    if (source_start + source_size + 1u != raw_size)
        return EVO_PROGRAM_UNAVAILABLE;
    if (!destination && !capacity) return (int32_t)source_size;
    if (source_size > capacity) return EVO_PROGRAM_BAD_ARGUMENT;
    uint8_t *out = (uint8_t *)destination;
    for (uint32_t at = 0; at < source_size; ++at)
        out[at] = body[source_start + at];
    return (int32_t)source_size;
}

/* Read the raw token stream of one named RAM list on OS 7.1.0.4421.
 * The list's numbers are OS expression tokens, not C integers or floats.
 * Capacity and return value count uint16_t tokens. A null destination and
 * zero capacity query the token count; elements_out is optional. Only live
 * RAM lists with a bounded, well-formed token stream are supported.
 */
EVO_INLINE int32_t evo_ram_list_tokens(const char *name, uint16_t *destination,
                                       uint32_t capacity,
                                       uint16_t *elements_out) {
    if (!destination && capacity) return EVO_PROGRAM_BAD_ARGUMENT;
    uint32_t name_length = 0;
    int32_t slot = evo_ram_object_slot(name, 5u, 0xe836u, 0x611u, 0x602u,
                                       &name_length);
    if (slot < 0) return slot;
    uint32_t body_at = *(volatile uint32_t *)(uintptr_t)((uint32_t)slot - 4u);
    if (body_at < 0x20100000u || body_at > 0x2017fff0u ||
            (body_at & 3u)) return EVO_PROGRAM_UNAVAILABLE;
    const volatile uint32_t *words =
        (const volatile uint32_t *)(uintptr_t)body_at;
    uint32_t elements = words[0] >> 16;
    uint32_t count = words[1];
    if ((words[0] & 0xffffu) != 0x0102u || !elements || elements > 100u ||
            count < elements + 2u || count > 4096u ||
            count > (0x20180000u - body_at - 8u) / 2u)
        return EVO_PROGRAM_UNAVAILABLE;
    const volatile uint16_t *tokens =
        (const volatile uint16_t *)(uintptr_t)(body_at + 8u);
    if (tokens[0] != 0xe5u || tokens[count - 1u] != 0xd9u)
        return EVO_PROGRAM_UNAVAILABLE;
    if (!destination && !capacity) {
        if (elements_out) *elements_out = (uint16_t)elements;
        return (int32_t)count;
    }
    if (count > capacity) return EVO_PROGRAM_BAD_ARGUMENT;
    for (uint32_t at = 0; at < count; ++at) destination[at] = tokens[at];
    if (elements_out) *elements_out = (uint16_t)elements;
    return (int32_t)count;
}

/* Experimental OS 7.1.0.4421 RAM-only compare-and-replace for an existing
 * three-element list of one-token integers from 0 through 99. Values are in
 * normal list order; the OS token body stores them in reverse order. This
 * does not create or register a variable and cannot replace write_var.
 * A mismatch or malformed object returns UNAVAILABLE without writing.
 */
EVO_INLINE int32_t evo_ram_list_replace3_small(const char *name,
                                                const uint16_t expected[3],
                                                const uint16_t replacement[3]) {
    if (!name || !expected || !replacement) return EVO_PROGRAM_BAD_ARGUMENT;
    for (uint32_t at = 0; at < 3u; ++at)
        if (expected[at] > 99u || replacement[at] > 99u)
            return EVO_PROGRAM_BAD_ARGUMENT;
    uint16_t tokens[11], elements = 0;
    if (evo_ram_list_tokens(name, tokens, 11u, &elements) != 11 ||
            elements != 3u) return EVO_PROGRAM_UNAVAILABLE;
    if (tokens[0] != 0xe5u || tokens[2] != 1u ||
            tokens[3] != 31u || tokens[5] != 1u ||
            tokens[6] != 31u || tokens[8] != 1u ||
            tokens[9] != 31u || tokens[10] != 0xd9u ||
            tokens[1] != expected[2] || tokens[4] != expected[1] ||
            tokens[7] != expected[0]) return EVO_PROGRAM_UNAVAILABLE;
    uint32_t name_length = 0;
    int32_t slot = evo_ram_object_slot(name, 5u, 0xe836u, 0x611u,
                                       0x602u, &name_length);
    if (slot < 0 || (uint32_t)slot < 0x20100004u)
        return EVO_PROGRAM_UNAVAILABLE;
    uint32_t body_at = *(volatile uint32_t *)(uintptr_t)((uint32_t)slot - 4u);
    if (body_at < 0x20100000u || body_at > 0x2017ffe0u ||
            (body_at & 3u) ||
            *(volatile uint32_t *)(uintptr_t)body_at != 0x00030102u ||
            *(volatile uint32_t *)(uintptr_t)(body_at + 4u) != 11u)
        return EVO_PROGRAM_UNAVAILABLE;
    volatile uint16_t *live = (volatile uint16_t *)(uintptr_t)(body_at + 8u);
    for (uint32_t at = 0; at < 11u; ++at)
        if (live[at] != tokens[at]) return EVO_PROGRAM_UNAVAILABLE;
    live[1] = replacement[2];
    live[4] = replacement[1];
    live[7] = replacement[0];
    return 3;
}

/* Opt-in, emulator-validated OS 7.1.0.4421 helper to create one RAM list of
 * exactly three one-token integers (0..99). Names are exactly five uppercase
 * letters. Returns 3 on creation, 0 if an identical list already exists,
 * BAD_ARGUMENT for unsupported input, or UNAVAILABLE on a name collision or
 * unexpected OS layout. It is not the general write_var service. The OS may
 * retain its temporary allocation if a late assignment check fails.
 */
EVO_INLINE int32_t evo_ram_create_list3_small(const char *name,
                                               const uint16_t values[3]) {
    if (!name || !values) return EVO_PROGRAM_BAD_ARGUMENT;
    uint16_t encoded[8] = {0x8200u, 0xe836u, 0u, 0u, 0u, 0u, 0u, 0u};
    char checked_name[6];
    for (uint32_t at = 0; at < 5u; ++at) {
        char letter = name[at];
        if (letter < 'A' || letter > 'Z') return EVO_PROGRAM_BAD_ARGUMENT;
        checked_name[at] = letter;
        encoded[at + 2u] = (uint16_t)(0xe800u + letter - 'A');
    }
    if (name[5] != 0) return EVO_PROGRAM_BAD_ARGUMENT;
    checked_name[5] = 0;
    for (uint32_t at = 0; at < 3u; ++at)
        if (values[at] > 99u) return EVO_PROGRAM_BAD_ARGUMENT;
    uint16_t wanted[3] = {values[0], values[1], values[2]};
    uint16_t found[11], elements = 0;
    int32_t count = evo_ram_list_tokens(checked_name, found, 11u, &elements);
    if (count == 11 && elements == 3u && found[0] == 0xe5u &&
            found[1] == wanted[2] && found[2] == 1u &&
            found[3] == 31u && found[4] == wanted[1] &&
            found[5] == 1u && found[6] == 31u &&
            found[7] == wanted[0] && found[8] == 1u &&
            found[9] == 31u && found[10] == 0xd9u)
        return 0;
    if (*(volatile uint32_t *)0x00382504u != 0xf0002500u ||
            *(volatile uint32_t *)0x00384a5cu != 0xb08db5f0u ||
            *(volatile uint32_t *)0x00451020u != 0x460cb51cu ||
            *(volatile uint32_t *)0x0044c088u != 0x47f0e92du)
        return EVO_PROGRAM_UNAVAILABLE;
    uint32_t manager_at = *(volatile uint32_t *)0x00392aa0u;
    if (manager_at < 0x20000000u || manager_at > 0x2017ffc0u ||
            (manager_at & 3u)) return EVO_PROGRAM_UNAVAILABLE;
    const volatile uint32_t *manager =
        (const volatile uint32_t *)(uintptr_t)manager_at;
    uint32_t start = manager[12], end = manager[11];
    if (start < 0x20100004u || end > 0x20180000u || start >= end ||
            end - start > 4096u || ((start | end) & 3u))
        return EVO_PROGRAM_UNAVAILABLE;
    for (uint32_t slot = start + 4u; slot < end; slot += 4u) {
        uint32_t at = *(volatile uint32_t *)(uintptr_t)slot;
        if (at < 0x20100000u || at > 0x2017ffd0u || (at & 3u)) continue;
        const volatile uint32_t *meta =
            (const volatile uint32_t *)(uintptr_t)at;
        if (meta[1] != 0u || meta[4] != slot - 4u) continue;
        const volatile uint16_t *tokens =
            (const volatile uint16_t *)(uintptr_t)(at + 24u);
        uint32_t plain = tokens[5] == 0u;
        uint32_t prefixed = tokens[0] == 0xe836u && tokens[6] == 0u;
        for (uint32_t index = 0; index < 5u; ++index) {
            plain &= tokens[index] == encoded[index + 2u];
            prefixed &= tokens[index + 1u] == encoded[index + 2u];
        }
        if (plain || prefixed) return EVO_PROGRAM_UNAVAILABLE;
    }
    uint32_t (*allocate)(uint32_t, uint32_t) =
        (uint32_t (*)(uint32_t, uint32_t))0x00451021u;
    uint32_t slot = allocate(1u, 35u);
    manager_at = *(volatile uint32_t *)0x00392aa0u;
    if (manager_at < 0x20000000u || manager_at > 0x2017ffc0u ||
            (manager_at & 3u)) return EVO_PROGRAM_UNAVAILABLE;
    manager = (const volatile uint32_t *)(uintptr_t)manager_at;
    start = manager[12], end = manager[11];
    if (start < 0x20100004u || end > 0x20180000u || start >= end ||
            end - start > 4096u || ((start | end) & 3u) ||
            slot < start || slot >= end || (slot & 3u))
        return EVO_PROGRAM_UNAVAILABLE;
    uint32_t body = *(volatile uint32_t *)(uintptr_t)slot;
    if (body < 0x20100000u || body > 0x2017ffe0u || (body & 3u) ||
            body + 35u > 0x20180000u)
        return EVO_PROGRAM_UNAVAILABLE;
    volatile uint8_t *bytes = (volatile uint8_t *)(uintptr_t)body;
    for (uint32_t at = 0; at < 35u; ++at) bytes[at] = 0u;
    *(volatile uint32_t *)(uintptr_t)body = 0x00030102u;
    *(volatile uint32_t *)(uintptr_t)(body + 4u) = 11u;
    volatile uint16_t *tokens = (volatile uint16_t *)(uintptr_t)(body + 8u);
    tokens[0] = 0xe5u;
    tokens[1] = wanted[2]; tokens[2] = 1u; tokens[3] = 31u;
    tokens[4] = wanted[1]; tokens[5] = 1u; tokens[6] = 31u;
    tokens[7] = wanted[0]; tokens[8] = 1u; tokens[9] = 31u;
    tokens[10] = 0xd9u;
    int32_t (*assign)(const uint16_t *, uint32_t, uint32_t) =
        (int32_t (*)(const uint16_t *, uint32_t, uint32_t))0x0044c089u;
    (void)assign(encoded + 1u, slot, 0u);
    count = evo_ram_list_tokens(checked_name, found, 11u, &elements);
    if (count != 11 || elements != 3u || found[0] != 0xe5u ||
            found[1] != wanted[2] || found[2] != 1u ||
            found[3] != 31u || found[4] != wanted[1] ||
            found[5] != 1u || found[6] != 31u ||
            found[7] != wanted[0] || found[8] != 1u ||
            found[9] != 31u || found[10] != 0xd9u)
        return EVO_PROGRAM_UNAVAILABLE;
    return 3;
}

/* Opt-in OS 7.1.0.4421 list creator for 1..8 integers in 0..999. The body
 * uses the stock reverse-order expression-token stream. Zero omits the 1
 * numeric marker. The OS export appends one zero byte per element, so the
 * managed allocation includes those bytes plus the stock two-byte margin.
 * Name and result semantics match evo_ram_create_list3_small(). This remains
 * a list-specific emulator-validated helper, not general write_var.
 */
EVO_INLINE int32_t evo_ram_create_small_int_list(const char *name,
                                                 const uint16_t *values,
                                                 uint32_t length) {
    if (!name || !values || length < 1u || length > 8u)
        return EVO_PROGRAM_BAD_ARGUMENT;
    uint16_t encoded[8] = {0x8200u, 0xe836u, 0u, 0u, 0u, 0u, 0u, 0u};
    char checked_name[6];
    for (uint32_t at = 0; at < 5u; ++at) {
        char letter = name[at];
        if (letter < 'A' || letter > 'Z') return EVO_PROGRAM_BAD_ARGUMENT;
        checked_name[at] = letter;
        encoded[at + 2u] = (uint16_t)(0xe800u + letter - 'A');
    }
    if (name[5] != 0) return EVO_PROGRAM_BAD_ARGUMENT;
    checked_name[5] = 0;
    uint16_t wanted[8], tokens[26], found[26], elements = 0;
    uint32_t token_count = 1u;
    tokens[0] = 0xe5u;
    for (uint32_t index = 0; index < length; ++index) {
        uint16_t value = values[index];
        if (value > 999u) return EVO_PROGRAM_BAD_ARGUMENT;
        wanted[index] = value;
    }
    for (uint32_t index = length; index > 0u; --index) {
        uint16_t value = wanted[index - 1u];
        tokens[token_count++] = value;
        if (value) tokens[token_count++] = 1u;
        tokens[token_count++] = 31u;
    }
    tokens[token_count++] = 0xd9u;
    int32_t count = evo_ram_list_tokens(checked_name, found, 26u, &elements);
    if (count == (int32_t)token_count && elements == length) {
        uint32_t same = 1u;
        for (uint32_t at = 0; at < token_count; ++at)
            same &= found[at] == tokens[at];
        if (same) return 0;
    }
    if (*(volatile uint32_t *)0x00382504u != 0xf0002500u ||
            *(volatile uint32_t *)0x00384a5cu != 0xb08db5f0u ||
            *(volatile uint32_t *)0x00451020u != 0x460cb51cu ||
            *(volatile uint32_t *)0x0044c088u != 0x47f0e92du)
        return EVO_PROGRAM_UNAVAILABLE;
    uint32_t manager_at = *(volatile uint32_t *)0x00392aa0u;
    if (manager_at < 0x20000000u || manager_at > 0x2017ffc0u ||
            (manager_at & 3u)) return EVO_PROGRAM_UNAVAILABLE;
    const volatile uint32_t *manager =
        (const volatile uint32_t *)(uintptr_t)manager_at;
    uint32_t start = manager[12], end = manager[11];
    if (start < 0x20100004u || end > 0x20180000u || start >= end ||
            end - start > 4096u || ((start | end) & 3u))
        return EVO_PROGRAM_UNAVAILABLE;
    for (uint32_t slot = start + 4u; slot < end; slot += 4u) {
        uint32_t at = *(volatile uint32_t *)(uintptr_t)slot;
        if (at < 0x20100000u || at > 0x2017ffd0u || (at & 3u)) continue;
        const volatile uint32_t *meta =
            (const volatile uint32_t *)(uintptr_t)at;
        if (meta[1] != 0u || meta[4] != slot - 4u) continue;
        const volatile uint16_t *named =
            (const volatile uint16_t *)(uintptr_t)(at + 24u);
        uint32_t plain = named[5] == 0u;
        uint32_t prefixed = named[0] == 0xe836u && named[6] == 0u;
        for (uint32_t index = 0; index < 5u; ++index) {
            plain &= named[index] == encoded[index + 2u];
            prefixed &= named[index + 1u] == encoded[index + 2u];
        }
        if (plain || prefixed) return EVO_PROGRAM_UNAVAILABLE;
    }
    uint32_t allocation_bytes = 10u + 2u * token_count + length;
    uint32_t (*allocate)(uint32_t, uint32_t) =
        (uint32_t (*)(uint32_t, uint32_t))0x00451021u;
    uint32_t slot = allocate(1u, allocation_bytes);
    manager_at = *(volatile uint32_t *)0x00392aa0u;
    if (manager_at < 0x20000000u || manager_at > 0x2017ffc0u ||
            (manager_at & 3u)) return EVO_PROGRAM_UNAVAILABLE;
    manager = (const volatile uint32_t *)(uintptr_t)manager_at;
    start = manager[12], end = manager[11];
    if (start < 0x20100004u || end > 0x20180000u || start >= end ||
            end - start > 4096u || ((start | end) & 3u) ||
            slot < start || slot >= end || (slot & 3u))
        return EVO_PROGRAM_UNAVAILABLE;
    uint32_t body = *(volatile uint32_t *)(uintptr_t)slot;
    if (body < 0x20100000u || body > 0x2017ffe0u || (body & 3u) ||
            body + allocation_bytes > 0x20180000u)
        return EVO_PROGRAM_UNAVAILABLE;
    volatile uint8_t *bytes = (volatile uint8_t *)(uintptr_t)body;
    for (uint32_t at = 0; at < allocation_bytes; ++at) bytes[at] = 0u;
    *(volatile uint32_t *)(uintptr_t)body =
        (length << 16) | 0x0102u;
    *(volatile uint32_t *)(uintptr_t)(body + 4u) = token_count;
    volatile uint16_t *out = (volatile uint16_t *)(uintptr_t)(body + 8u);
    for (uint32_t at = 0; at < token_count; ++at) out[at] = tokens[at];
    int32_t (*assign)(const uint16_t *, uint32_t, uint32_t) =
        (int32_t (*)(const uint16_t *, uint32_t, uint32_t))0x0044c089u;
    (void)assign(encoded + 1u, slot, 0u);
    count = evo_ram_list_tokens(checked_name, found, 26u, &elements);
    if (count != (int32_t)token_count || elements != length)
        return EVO_PROGRAM_UNAVAILABLE;
    for (uint32_t at = 0; at < token_count; ++at)
        if (found[at] != tokens[at]) return EVO_PROGRAM_UNAVAILABLE;
    return (int32_t)length;
}

/* Bounded, typed RAM variable read for the two OS formats validated so far.
 * Type IDs match the OS variable types: Python script (15) and list (1).
 * Python results are source bytes; list results are the raw little-endian
 * expression-token stream, including its E5/D9 delimiters. The list length
 * is in bytes, unlike evo_ram_list_tokens() which counts uint16_t tokens.
 * A null destination with zero capacity queries the length. A list output
 * buffer must be halfword aligned. Missing or archived variables return
 * UNAVAILABLE. No OS write route is implied by this read-only helper.
 */
#define EVO_RAM_VAR_PYTHON 15u
#define EVO_RAM_VAR_LIST 1u
#define EVO_RAM_VAR_MAX_BYTES 8192u

EVO_INLINE int32_t evo_ram_read_typed(const char *name, uint32_t type_id,
                                     void *destination, uint32_t capacity) {
    if (!destination && capacity) return EVO_PROGRAM_BAD_ARGUMENT;
    if (type_id == EVO_RAM_VAR_PYTHON) {
        int32_t length = evo_ram_python_source(name, 0, 0);
        if (length < 0) return length;
        if ((uint32_t)length > EVO_RAM_VAR_MAX_BYTES)
            return EVO_PROGRAM_UNAVAILABLE;
        if (!destination && !capacity) return length;
        if ((uint32_t)length > capacity) return EVO_PROGRAM_BAD_ARGUMENT;
        return evo_ram_python_source(name, destination, capacity);
    }
    if (type_id == EVO_RAM_VAR_LIST) {
        int32_t tokens = evo_ram_list_tokens(name, 0, 0, 0);
        if (tokens < 0) return tokens;
        uint32_t bytes = (uint32_t)tokens * 2u;
        if (bytes > EVO_RAM_VAR_MAX_BYTES) return EVO_PROGRAM_UNAVAILABLE;
        if (!destination && !capacity) return (int32_t)bytes;
        if ((uintptr_t)destination & 1u || bytes > capacity)
            return EVO_PROGRAM_BAD_ARGUMENT;
        int32_t copied = evo_ram_list_tokens(name, (uint16_t *)destination,
                                             capacity / 2u, 0);
        return copied < 0 ? copied : copied * 2;
    }
    return EVO_PROGRAM_BAD_ARGUMENT;
}

EVO_INLINE void evo_fill_rect(const evo_program_api_v1 *api,
                                 uint16_t x, uint16_t y, uint16_t width,
                                 uint16_t height, uint16_t color) {
    if (!api || !api->framebuffer || x >= api->width || y >= api->height)
        return;
    uint32_t right = (uint32_t)x + width;
    uint32_t bottom = (uint32_t)y + height;
    if (right > api->width) right = api->width;
    if (bottom > api->height) bottom = api->height;
    for (uint32_t row = y; row < bottom; ++row)
        for (uint32_t col = x; col < right; ++col)
            api->framebuffer[row * api->stride + col] = color;
}

/* Compact original 3x5 font. Each group of three bits is one pixel row.
 * Lowercase ASCII uses the matching uppercase glyph. Unsupported characters
 * render as a blank cell. The explicit byte count bounds text reads.
 */
#define EVO_GLYPH3(a,b,c,d,e) ((uint16_t)(((a) << 12) | ((b) << 9) | \
                                        ((c) << 6) | ((d) << 3) | (e)))
EVO_INLINE uint16_t evo_glyph3x5(char character) {
    if (character >= 'a' && character <= 'z') character -= 'a' - 'A';
    switch (character) {
    case 'A': return EVO_GLYPH3(2,5,7,5,5);
    case 'B': return EVO_GLYPH3(6,5,6,5,6);
    case 'C': return EVO_GLYPH3(3,4,4,4,3);
    case 'D': return EVO_GLYPH3(6,5,5,5,6);
    case 'E': return EVO_GLYPH3(7,4,6,4,7);
    case 'F': return EVO_GLYPH3(7,4,6,4,4);
    case 'G': return EVO_GLYPH3(3,4,5,5,3);
    case 'H': return EVO_GLYPH3(5,5,7,5,5);
    case 'I': return EVO_GLYPH3(7,2,2,2,7);
    case 'J': return EVO_GLYPH3(1,1,1,5,2);
    case 'K': return EVO_GLYPH3(5,5,6,5,5);
    case 'L': return EVO_GLYPH3(4,4,4,4,7);
    case 'M': return EVO_GLYPH3(5,7,7,5,5);
    case 'N': return EVO_GLYPH3(5,7,7,7,5);
    case 'O': return EVO_GLYPH3(2,5,5,5,2);
    case 'P': return EVO_GLYPH3(6,5,6,4,4);
    case 'Q': return EVO_GLYPH3(2,5,5,7,3);
    case 'R': return EVO_GLYPH3(6,5,6,5,5);
    case 'S': return EVO_GLYPH3(3,4,2,1,6);
    case 'T': return EVO_GLYPH3(7,2,2,2,2);
    case 'U': return EVO_GLYPH3(5,5,5,5,7);
    case 'V': return EVO_GLYPH3(5,5,5,5,2);
    case 'W': return EVO_GLYPH3(5,5,7,7,5);
    case 'X': return EVO_GLYPH3(5,5,2,5,5);
    case 'Y': return EVO_GLYPH3(5,5,2,2,2);
    case 'Z': return EVO_GLYPH3(7,1,2,4,7);
    case '0': return EVO_GLYPH3(7,5,5,5,7);
    case '1': return EVO_GLYPH3(2,6,2,2,7);
    case '2': return EVO_GLYPH3(6,1,7,4,7);
    case '3': return EVO_GLYPH3(6,1,3,1,6);
    case '4': return EVO_GLYPH3(5,5,7,1,1);
    case '5': return EVO_GLYPH3(7,4,6,1,6);
    case '6': return EVO_GLYPH3(3,4,7,5,7);
    case '7': return EVO_GLYPH3(7,1,2,2,2);
    case '8': return EVO_GLYPH3(7,5,7,5,7);
    case '9': return EVO_GLYPH3(7,5,7,1,6);
    case ':': return EVO_GLYPH3(0,2,0,2,0);
    case '.': return EVO_GLYPH3(0,0,0,0,2);
    case '-': return EVO_GLYPH3(0,0,7,0,0);
    case '/': return EVO_GLYPH3(1,1,2,4,4);
    case '!': return EVO_GLYPH3(2,2,2,0,2);
    case '?': return EVO_GLYPH3(6,1,2,0,2);
    case '_': return EVO_GLYPH3(0,0,0,0,7);
    default: return 0;
    }
}
#undef EVO_GLYPH3

/* Draw at most 256 supplied ASCII bytes. One cell is 4x6 pixels at scale 1;
 * a newline starts another row. Opaque mode fills the whole cell with bg.
 */
EVO_INLINE void evo_draw_text_n(const evo_program_api_v1 *api,
                                uint16_t x, uint16_t y, const char *text,
                                uint32_t length, uint8_t scale,
                                uint16_t fg, uint16_t bg, uint8_t opaque) {
    if (!api || !api->framebuffer || !text || !scale || scale > 4 ||
            length > 256) return;
    uint32_t left = x, col = x, row = y;
    for (uint32_t at = 0; at < length; ++at) {
        if (text[at] == '\n') {
            col = left;
            row += 6u * scale;
            continue;
        }
        if (opaque && col < api->width && row < api->height)
            evo_fill_rect(api, (uint16_t)col, (uint16_t)row,
                          4u * scale, 6u * scale, bg);
        uint16_t glyph = evo_glyph3x5(text[at]);
        for (uint32_t gy = 0; gy < 5; ++gy) {
            uint32_t bits = (glyph >> (12u - 3u * gy)) & 7u;
            for (uint32_t gx = 0; gx < 3; ++gx) {
                uint32_t px = col + gx * scale, py = row + gy * scale;
                if ((bits & (4u >> gx)) && px < api->width && py < api->height)
                    evo_fill_rect(api, (uint16_t)px, (uint16_t)py,
                                  scale, scale, fg);
            }
        }
        col += 4u * scale;
    }
}

/* Source is width*height RGB565 pixels in row-major order. A matching
 * transparent color is skipped when use_transparency is nonzero. */
EVO_INLINE void evo_blit_rgb565(const evo_program_api_v1 *api,
                                uint16_t x, uint16_t y,
                                const uint16_t *source,
                                uint16_t width, uint16_t height,
                                uint16_t transparent,
                                uint8_t use_transparency) {
    if (!api || !api->framebuffer || !source || x >= api->width ||
            y >= api->height) return;
    uint32_t draw_width = width;
    uint32_t draw_height = height;
    if (draw_width > api->width - x) draw_width = api->width - x;
    if (draw_height > api->height - y) draw_height = api->height - y;
    for (uint32_t row = 0; row < draw_height; ++row)
        for (uint32_t col = 0; col < draw_width; ++col) {
            uint16_t color = source[row * width + col];
            if (!use_transparency || color != transparent)
                api->framebuffer[(y + row) * api->stride + x + col] = color;
        }
}

#endif
