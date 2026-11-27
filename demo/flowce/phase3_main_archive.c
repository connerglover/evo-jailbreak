/* Emulator-only Archive adapter trial for FlowEVO session.xw.
 * OS 7.1.0.4421 service signatures were inferred from Memory Management.
 * The linked main1 image still uses unowned trial RAM and is not hardware safe.
 */
#include <stdint.h>
#include "phase3_main_archive_prefix.h"

#define SESSION_CAPACITY 24576u
#define FLASH_START 0x00c00000u /* 4 MiB trial window around the 3 MiB Archive */
#define FLASH_END 0x01000000u
#define RECORD_HEADER_BYTES 24u
#define RECORD_VERSION 2u
#define ARCHIVE_TYPE 19u
#define NAME_BYTES 14u

typedef int (*create_fn)(unsigned, const void *, unsigned, unsigned,
                         unsigned, unsigned, unsigned);
typedef int (*write_fn)(unsigned, const void *, unsigned, unsigned,
                        const void *, unsigned);
typedef int (*delete_fn)(unsigned, const void *, unsigned, unsigned);

volatile unsigned evo_archive_save_calls;
volatile unsigned evo_archive_save_failures;
volatile unsigned evo_archive_load_calls;
volatile unsigned evo_archive_last_generation;

static uint32_t word(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static void put_word(uint8_t *p, uint32_t value) {
    for (unsigned i = 0; i < 4; ++i) p[i] = (uint8_t)(value >> (i * 8));
}

static uint32_t checksum(const uint8_t *data, unsigned length) {
    uint32_t crc = 0xffffffffu;
    for (unsigned i = 0; i < length; ++i) {
        crc ^= data[i];
        for (unsigned bit = 0; bit < 8; ++bit)
            crc = (crc >> 1) ^ (0xedb88320u & (0u - (crc & 1u)));
    }
    return ~crc;
}

static void token_name(unsigned slot, uint16_t name[7]) {
    static const uint16_t common[6] = {
        0xe805u, 0xe804u, 0xe812u, 0xe804u, 0xe812u, 0xe812u
    };
    for (unsigned i = 0; i < 6; ++i) name[i] = common[i];
    name[6] = (uint16_t)(0xe401u + slot);
}

/* The active 0x23455432 metadata header follows the module body in Archive.
 * Looking for a header as well as valid FEVS data finds an incomplete target
 * left by a failed write, so it can be removed before that slot is reused.
 */
static const uint8_t *module_header(unsigned slot) {
    uint16_t name[7];
    token_name(slot, name);
    for (uintptr_t at = FLASH_END - 44u; at >= FLASH_START; at -= 4u) {
        const uint8_t *p = (const uint8_t *)at;
        if (word(p) != 0x23455432u || word(p + 4) != 255u ||
            word(p + 12) != ARCHIVE_TYPE || word(p + 20) != 8u ||
            word(p + 24) != NAME_BYTES) continue;
        for (unsigned i = 0; i < 7; ++i)
            if ((uint16_t)(p[28 + 2 * i] | (p[29 + 2 * i] << 8)) != name[i])
                goto next_header;
        return p;
next_header:;
    }
    return 0;
}

struct record {
    const uint8_t *bytes;
    unsigned length;
    unsigned generation;
    unsigned slot;
};

static struct record newest_record(void) {
    struct record best = {0, 0, 0, 0};
    for (unsigned index = 0; index < 2; ++index) {
        const uint8_t *metadata = module_header(index);
        if (!metadata) continue;
        unsigned total = word(metadata + 16);
        if (total < 8u + sizeof evo_module_prefix + RECORD_HEADER_BYTES + 9u ||
            total > 8u + sizeof evo_module_prefix + RECORD_HEADER_BYTES + SESSION_CAPACITY + 1u)
            continue;
        uintptr_t body_address = (uintptr_t)metadata - ((total + 3u) & ~3u);
        if (body_address < FLASH_START) continue;
        const uint8_t *body = (const uint8_t *)body_address;
        if (word(body) != 1u || word(body + 4) != 0x1301u) continue;
        const uint8_t *p = body + 8u + sizeof evo_module_prefix;
        if (word(p) != 0x53564546u || word(p + 4) != RECORD_VERSION) continue;
        unsigned generation = word(p + 8);
        unsigned length = word(p + 12);
        unsigned slot = word(p + 20);
        if (!generation || length < 8u || length > SESSION_CAPACITY || slot != index ||
            total != 8u + sizeof evo_module_prefix + RECORD_HEADER_BYTES + length + 1u ||
            checksum(p + RECORD_HEADER_BYTES, length) != word(p + 16)) continue;
        if (!best.bytes || generation > best.generation) {
            best.bytes = p + RECORD_HEADER_BYTES;
            best.length = length;
            best.generation = generation;
            best.slot = slot;
        }
    }
    return best;
}

int evo_archive_load_session(char *destination, unsigned capacity, unsigned *length) {
    ++evo_archive_load_calls;
    struct record best = newest_record();
    if (!best.bytes || best.length > capacity || !destination || !length) return 0;
    for (unsigned i = 0; i < best.length; ++i) destination[i] = (char)best.bytes[i];
    destination[best.length] = 0;
    *length = best.length;
    evo_archive_last_generation = best.generation;
    return 1;
}

int evo_archive_save_session(const char *data, unsigned length) {
    ++evo_archive_save_calls;
    if (!data || length < 8u || length > SESSION_CAPACITY) goto fail;
    struct record best = newest_record();
    unsigned slot = best.bytes ? (best.slot ^ 1u) : 0u;
    unsigned generation = best.bytes ? best.generation + 1u : 1u;
    if (!generation) goto fail;
    uint16_t name[7];
    token_name(slot, name);
    if (module_header(slot) &&
        ((delete_fn)0x0044bcd1u)(ARCHIVE_TYPE, name, NAME_BYTES, 1u) != 1)
        goto fail;
    uint8_t prefix[sizeof evo_module_prefix];
    for (unsigned i = 0; i < sizeof prefix; ++i) prefix[i] = evo_module_prefix[i];
    prefix[EVO_PREFIX_NAME_DIGIT_OFFSET] = (uint8_t)('0' + slot);
    prefix[EVO_PREFIX_FILENAME_DIGIT_OFFSET] = (uint8_t)('0' + slot);
    unsigned inner_length = sizeof prefix + RECORD_HEADER_BYTES + length + 1u;
    put_word(prefix + 4, inner_length);
    put_word(prefix + 20, 0x02000000u | (EVO_MPY_BASE_BYTES + RECORD_HEADER_BYTES + length));
    if (((create_fn)0x0044bcc7u)(ARCHIVE_TYPE, name, NAME_BYTES, inner_length,
                                  8u, 0u, 0u) != 0) goto fail;
    static const uint8_t module_header[8] = {1, 0, 0, 0, 1, 19, 0, 0};
    write_fn write = (write_fn)0x0044bcbd;
    if (write(ARCHIVE_TYPE, name, NAME_BYTES, 0u, module_header, 8u) != 0 ||
        write(ARCHIVE_TYPE, name, NAME_BYTES, 8u, prefix, sizeof prefix) != 0)
        goto fail;
    uint8_t record_header[RECORD_HEADER_BYTES];
    put_word(record_header, 0x53564546u); /* FEVS */
    put_word(record_header + 4, RECORD_VERSION);
    put_word(record_header + 8, generation);
    put_word(record_header + 12, length);
    put_word(record_header + 16, checksum((const uint8_t *)data, length));
    put_word(record_header + 20, slot);
    unsigned offset = 8u + sizeof prefix;
    if (write(ARCHIVE_TYPE, name, NAME_BYTES, offset,
              record_header, RECORD_HEADER_BYTES) != 0 ||
        write(ARCHIVE_TYPE, name, NAME_BYTES, offset + RECORD_HEADER_BYTES,
              data, length) != 0) goto fail;
    uint8_t zero = 0;
    if (write(ARCHIVE_TYPE, name, NAME_BYTES,
              offset + RECORD_HEADER_BYTES + length, &zero, 1u) != 0)
        goto fail;
    struct record saved = newest_record();
    if (!saved.bytes || saved.generation != generation || saved.slot != slot ||
        saved.length != length) goto fail;
    evo_archive_last_generation = generation;
    return 1;
fail:
    ++evo_archive_save_failures;
    return 0;
}
