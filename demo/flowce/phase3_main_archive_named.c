/* Emulator trial: named FlowEVO files in OS 7.1.0.4421 Archive modules.
 * Each file has a stable numeric ID and two CRC-checked generations. The
 * original filename is inside the record so the File menu can enumerate it.
 */
#include <stdint.h>
#include "phase3_main_archive_prefix.h"

#define FLASH_START 0x00c00000u
#define FLASH_END 0x01000000u
/* A 99 x 99 binary matrix is 78,416 bytes including its eight-byte header. */
#define MAX_FILE_BYTES 78416u
#define MAX_NAME_BYTES 32u
#define MAX_FILE_ID 899u /* 900..999 reserved for downloaded carriers */
#define HEADER_BYTES 32u
#define MODULE_TYPE 19u
#define MODULE_NAME_BYTES 14u
#define MAGIC 0x4e564546u /* FEVN */

typedef int (*create_fn)(unsigned, const void *, unsigned, unsigned,
                         unsigned, unsigned, unsigned);
typedef int (*write_fn)(unsigned, const void *, unsigned, unsigned,
                        const void *, unsigned);
typedef int (*delete_fn)(unsigned, const void *, unsigned, unsigned);

volatile unsigned evo_named_save_calls;
volatile unsigned evo_named_save_failures;
volatile unsigned evo_named_read_calls;
volatile unsigned evo_named_list_calls;
volatile unsigned evo_named_last_id;
volatile unsigned evo_named_last_generation;

struct named_record {
    const char *name;
    const char *data;
    unsigned id;
    unsigned slot;
    unsigned generation;
    unsigned name_length;
    unsigned length;
};

static uint32_t word(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static void put_word(uint8_t *p, uint32_t value) {
    for (unsigned i = 0; i < 4; ++i) p[i] = (uint8_t)(value >> (i * 8));
}

static uint32_t crc_add(uint32_t crc, const uint8_t *p, unsigned length) {
    for (unsigned i = 0; i < length; ++i) {
        crc ^= p[i];
        for (unsigned bit = 0; bit < 8; ++bit)
            crc = (crc >> 1) ^ (0xedb88320u & (0u - (crc & 1u)));
    }
    return crc;
}

static unsigned name_length(const char *name) {
    if (!name) return 0;
    unsigned length = 0;
    while (name[length]) {
        unsigned char c = (unsigned char)name[length];
        if (length == MAX_NAME_BYTES || c < 32u || c > 126u ||
            c == '/' || c == '\\' || c == ':') return 0;
        ++length;
    }
    return length;
}

static int same_name(const char *a, const char *b) {
    while (*a && *a == *b) { ++a; ++b; }
    return *a == *b;
}

static void module_name(unsigned id, unsigned slot, char name[7], uint16_t tokens[7]) {
    name[0] = 'F'; name[1] = 'E'; name[2] = 'F';
    name[3] = (char)('0' + id / 100u);
    name[4] = (char)('0' + id / 10u % 10u);
    name[5] = (char)('0' + id % 10u);
    name[6] = (char)('0' + slot);
    tokens[0] = 0xe805u; tokens[1] = 0xe804u; tokens[2] = 0xe805u;
    for (unsigned i = 3; i < 7; ++i)
        tokens[i] = (uint16_t)(0xe401u + name[i] - '0');
}

static int metadata_id(const uint8_t *p, unsigned *id, unsigned *slot) {
    if (word(p) != 0x23455432u || word(p + 4) != 255u ||
        word(p + 12) != MODULE_TYPE || word(p + 20) != 8u ||
        word(p + 24) != MODULE_NAME_BYTES) return 0;
    if ((uint16_t)(p[28] | (p[29] << 8)) != 0xe805u ||
        (uint16_t)(p[30] | (p[31] << 8)) != 0xe804u ||
        (uint16_t)(p[32] | (p[33] << 8)) != 0xe805u) return 0;
    unsigned digits[4];
    for (unsigned i = 0; i < 4; ++i) {
        uint16_t token = (uint16_t)(p[34 + 2 * i] | (p[35 + 2 * i] << 8));
        if (token < 0xe401u || token > 0xe40au) return 0;
        digits[i] = token - 0xe401u;
    }
    if (digits[3] > 1u) return 0;
    *id = digits[0] * 100u + digits[1] * 10u + digits[2];
    *slot = digits[3];
    return 1;
}

static int parse_record(const uint8_t *metadata, struct named_record *record) {
    unsigned id, slot;
    if (!metadata_id(metadata, &id, &slot)) return 0;
    unsigned total = word(metadata + 16);
    if (total < 8u + sizeof evo_module_prefix + HEADER_BYTES + 4u ||
        total > 8u + sizeof evo_module_prefix + HEADER_BYTES +
                MAX_NAME_BYTES + 1u + MAX_FILE_BYTES + 1u) return 0;
    uintptr_t body_at = (uintptr_t)metadata - ((total + 3u) & ~3u);
    if (body_at < FLASH_START) return 0;
    const uint8_t *body = (const uint8_t *)body_at;
    if (word(body) != 1u || word(body + 4) != 0x1301u) return 0;
    const uint8_t *header = body + 8u + sizeof evo_module_prefix;
    if (word(header) != MAGIC || word(header + 4) != 1u ||
        word(header + 20) != id || word(header + 24) != slot) return 0;
    unsigned generation = word(header + 8);
    unsigned length = word(header + 12);
    unsigned namelen = word(header + 28);
    if (!generation || !length || length > MAX_FILE_BYTES ||
        !namelen || namelen > MAX_NAME_BYTES ||
        total != 8u + sizeof evo_module_prefix + HEADER_BYTES +
                 namelen + 1u + length + 1u) return 0;
    const char *name = (const char *)(header + HEADER_BYTES);
    const char *data = name + namelen + 1u;
    if (name[namelen] || data[length] || name_length(name) != namelen) return 0;
    uint32_t crc = crc_add(0xffffffffu, (const uint8_t *)name, namelen);
    crc = ~crc_add(crc, (const uint8_t *)data, length);
    if (crc != word(header + 16)) return 0;
    *record = (struct named_record){name, data, id, slot, generation, namelen, length};
    return 1;
}

static int find_named(const char *name, struct named_record *best,
                      unsigned *maximum_id) {
    int found = 0;
    for (uintptr_t at = FLASH_END - 44u; at >= FLASH_START; at -= 4u) {
        const uint8_t *p = (const uint8_t *)at;
        unsigned id, slot;
        if (!metadata_id(p, &id, &slot)) continue;
        if (maximum_id && id <= MAX_FILE_ID &&
            (*maximum_id == 0xffffffffu || id > *maximum_id))
            *maximum_id = id;
        struct named_record candidate;
        if (parse_record(p, &candidate) && same_name(candidate.name, name) &&
            (!found || candidate.generation > best->generation)) {
            *best = candidate;
            found = 1;
        }
    }
    return found;
}

static const uint8_t *module_header(unsigned id, unsigned slot) {
    for (uintptr_t at = FLASH_END - 44u; at >= FLASH_START; at -= 4u) {
        const uint8_t *p = (const uint8_t *)at;
        unsigned candidate_id, candidate_slot;
        if (metadata_id(p, &candidate_id, &candidate_slot) &&
            candidate_id == id && candidate_slot == slot) return p;
    }
    return 0;
}

int evo_archive_exists_named(const char *name) {
    if (!name_length(name)) return 0;
    struct named_record found;
    return find_named(name, &found, 0);
}

const char *evo_archive_read_named(const char *name) {
    ++evo_named_read_calls;
    if (!name_length(name)) return 0;
    struct named_record found;
    if (!find_named(name, &found, 0)) return 0;
    evo_named_last_id = found.id;
    evo_named_last_generation = found.generation;
    return found.data;
}

// Equations contain binary TI tokens, so strlen() cannot recover their size.
int evo_archive_read_named_bytes(const char *name, const unsigned char **data,
                                 int *length) {
    if (data) *data = 0;
    if (length) *length = 0;
    ++evo_named_read_calls;
    if (!data || !length || !name_length(name)) return 0;
    struct named_record found;
    if (!find_named(name, &found, 0)) return 0;
    evo_named_last_id = found.id;
    evo_named_last_generation = found.generation;
    *data = (const unsigned char *)found.data;
    *length = (int)found.length;
    return 1;
}

static int suffix_match(const char *name, unsigned length, const char *extension) {
    if (!extension || !extension[0]) return 1;
    if (extension[0] != '*') return 0;
    unsigned suffix = name_length(extension + 1);
    if (!suffix || suffix > length) return 0;
    for (unsigned i = 0; i < suffix; ++i)
        if (name[length - suffix + i] != extension[1 + i]) return 0;
    return 1;
}

int evo_archive_list_named(const char *extension, const char **names, int maximum) {
    ++evo_named_list_calls;
    if (!names || maximum < 2) return 0;
    if (maximum > 32) maximum = 32;
    unsigned ids[31], generations[31];
    int count = 0;
    for (uintptr_t at = FLASH_END - 44u; at >= FLASH_START; at -= 4u) {
        struct named_record candidate;
        if (!parse_record((const uint8_t *)at, &candidate) ||
            !suffix_match(candidate.name, candidate.name_length, extension)) continue;
        int found = -1;
        for (int i = 0; i < count; ++i)
            if (ids[i] == candidate.id) { found = i; break; }
        if (found >= 0) {
            if (candidate.generation > generations[found]) {
                generations[found] = candidate.generation;
                names[found] = candidate.name;
            }
        } else if (count < maximum - 1) {
            ids[count] = candidate.id;
            generations[count] = candidate.generation;
            names[count++] = candidate.name;
        }
    }
    return count;
}

int evo_archive_save_named(const char *name, const char *data, unsigned length) {
    ++evo_named_save_calls;
    unsigned namelen = name_length(name);
    if (!namelen || !data || !length || length > MAX_FILE_BYTES) goto fail;
    struct named_record old;
    unsigned maximum_id = 0xffffffffu;
    int exists = find_named(name, &old, &maximum_id);
    unsigned id = exists ? old.id : maximum_id == 0xffffffffu ? 0u : maximum_id + 1u;
    unsigned slot = exists ? (old.slot ^ 1u) : 0u;
    unsigned generation = exists ? old.generation + 1u : 1u;
    if (id > MAX_FILE_ID || !generation) goto fail;
    char module[7];
    uint16_t tokens[7];
    module_name(id, slot, module, tokens);
    if (module_header(id, slot) &&
        ((delete_fn)0x0044bcd1u)(MODULE_TYPE, tokens, MODULE_NAME_BYTES, 1u) != 1)
        goto fail;
    uint8_t prefix[sizeof evo_module_prefix];
    for (unsigned i = 0; i < sizeof prefix; ++i) prefix[i] = evo_module_prefix[i];
    for (unsigned i = 0; i < 7; ++i) {
        prefix[EVO_PREFIX_NAME_OFFSET + i] = (uint8_t)module[i];
        prefix[EVO_PREFIX_FILENAME_OFFSET + i] = (uint8_t)module[i];
    }
    unsigned inner_length = sizeof prefix + HEADER_BYTES + namelen + 1u + length + 1u;
    put_word(prefix + 4, inner_length);
    put_word(prefix + 20, 0x02000000u |
             (EVO_MPY_BASE_BYTES + HEADER_BYTES + namelen + 1u + length));
    if (((create_fn)0x0044bcc7u)(MODULE_TYPE, tokens, MODULE_NAME_BYTES,
                                  inner_length, 8u, 0u, 0u) != 0) goto fail;
    static const uint8_t inner_header[8] = {1, 0, 0, 0, 1, 19, 0, 0};
    write_fn write = (write_fn)0x0044bcbd;
    if (write(MODULE_TYPE, tokens, MODULE_NAME_BYTES, 0u, inner_header, 8u) != 0 ||
        write(MODULE_TYPE, tokens, MODULE_NAME_BYTES, 8u, prefix, sizeof prefix) != 0)
        goto fail;
    uint32_t crc = crc_add(0xffffffffu, (const uint8_t *)name, namelen);
    crc = ~crc_add(crc, (const uint8_t *)data, length);
    uint8_t header[HEADER_BYTES];
    put_word(header, MAGIC);
    put_word(header + 4, 1u);
    put_word(header + 8, generation);
    put_word(header + 12, length);
    put_word(header + 16, crc);
    put_word(header + 20, id);
    put_word(header + 24, slot);
    put_word(header + 28, namelen);
    unsigned offset = 8u + sizeof prefix;
    uint8_t zero = 0;
    if (write(MODULE_TYPE, tokens, MODULE_NAME_BYTES, offset, header,
              HEADER_BYTES) != 0 ||
        write(MODULE_TYPE, tokens, MODULE_NAME_BYTES, offset + HEADER_BYTES,
              name, namelen) != 0 ||
        write(MODULE_TYPE, tokens, MODULE_NAME_BYTES,
              offset + HEADER_BYTES + namelen, &zero, 1u) != 0 ||
        write(MODULE_TYPE, tokens, MODULE_NAME_BYTES,
              offset + HEADER_BYTES + namelen + 1u, data, length) != 0 ||
        write(MODULE_TYPE, tokens, MODULE_NAME_BYTES,
              offset + HEADER_BYTES + namelen + 1u + length, &zero, 1u) != 0)
        goto fail;
    struct named_record saved;
    if (!find_named(name, &saved, 0) || saved.id != id ||
        saved.slot != slot || saved.generation != generation ||
        saved.length != length) goto fail;
    evo_named_last_id = id;
    evo_named_last_generation = generation;
    return 1;
fail:
    ++evo_named_save_failures;
    return 0;
}
