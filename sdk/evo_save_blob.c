#include "evo_save_blob.h"

#include "evo_save.h"

#include <stdint.h>

#define CHUNK_BYTES EVO_SAVE_BLOB_CHUNK_BYTES
#define CHUNKS EVO_SAVE_BLOB_CHUNKS_PER_BANK
#define ROOT_BYTES EVO_SAVE_BLOB_ROOT_BYTES

#if CHUNK_BYTES != EVO_SAVE_MAX_BYTES || EVO_SAVE_BLOB_BANKS != 2u || \
        EVO_SAVE_BLOB_FORMAT_VERSION != 1u || ROOT_BYTES != 11u
#error Blob format v1 must match the underlying save records
#endif

/* Shared scratch keeps a failed read from partly changing its destination.
 * App callbacks execute serially; this API is not reentrant. */
static uint8_t blob_scratch[EVO_SAVE_BLOB_MAX_BYTES];

static uint32_t crc_byte(uint32_t crc, uint8_t byte) {
    crc ^= byte;
    for (uint32_t bit = 0; bit < 8u; ++bit)
        crc = (crc >> 1) ^ ((crc & 1u) ? 0xedb88320u : 0u);
    return crc;
}

static uint32_t crc32(const uint8_t *data, uint32_t length) {
    uint32_t crc = 0xffffffffu;
    for (uint32_t at = 0; at < length; ++at)
        crc = crc_byte(crc, data[at]);
    return crc ^ 0xffffffffu;
}

static uint32_t valid_base(const char *base, uint32_t *length) {
    if (!base) return 0;
    uint32_t count = 0;
    while (count < 6u && base[count]) {
        if (base[count] < 'A' || base[count] > 'Z') return 0;
        ++count;
    }
    if (!count || count > 5u) return 0;
    *length = count;
    return 1;
}

static void name(char out[8], const char *base, uint32_t base_bytes,
                 char bank, char chunk) {
    for (uint32_t at = 0; at < base_bytes; ++at) out[at] = base[at];
    out[base_bytes] = bank;
    if (chunk) {
        out[base_bytes + 1u] = chunk;
        out[base_bytes + 2u] = 0;
    } else {
        out[base_bytes + 1u] = 0;
    }
}

static uint32_t get32(const uint8_t *data) {
    return (uint32_t)data[0] | ((uint32_t)data[1] << 8) |
           ((uint32_t)data[2] << 16) | ((uint32_t)data[3] << 24);
}

static void put32(uint8_t *data, uint32_t value) {
    for (uint32_t at = 0; at < 4u; ++at)
        data[at] = (uint8_t)(value >> (8u * at));
}

static int32_t read_root(const char *base, uint32_t base_bytes,
                         uint8_t root[ROOT_BYTES]) {
    char root_name[8];
    name(root_name, base, base_bytes, 'M', 0);
    int32_t size = evo_save_read(root_name, root, ROOT_BYTES);
    if (size < 0) return size;
    if (size != (int32_t)ROOT_BYTES || root[0] != 'E' || root[1] != 'V' ||
            root[2] != 'B' ||
            root[3] != (uint8_t)('0' + EVO_SAVE_BLOB_FORMAT_VERSION) ||
            root[4] >= EVO_SAVE_BLOB_BANKS ||
            ((uint32_t)root[5] | ((uint32_t)root[6] << 8)) >
                EVO_SAVE_BLOB_MAX_BYTES)
        return EVO_SAVE_CONFLICT;
    return size;
}

int32_t evo_save_blob_read(const char *base, void *destination,
                           uint32_t capacity) {
    uint32_t base_bytes = 0;
    if (!valid_base(base, &base_bytes) || (!destination && capacity))
        return EVO_SAVE_INVALID;
    uint8_t root[ROOT_BYTES];
    int32_t state = read_root(base, base_bytes, root);
    if (state < 0) return state;
    uint32_t length = (uint32_t)root[5] | ((uint32_t)root[6] << 8);
    if (destination && capacity < length) return EVO_SAVE_INVALID;
    uint32_t copied = 0;
    for (uint32_t chunk = 0; copied < length && chunk < CHUNKS; ++chunk) {
        uint32_t part = length - copied;
        if (part > CHUNK_BYTES) part = CHUNK_BYTES;
        char chunk_name[8];
        name(chunk_name, base, base_bytes, root[4] ? 'B' : 'A',
             (char)('A' + chunk));
        int32_t found = evo_save_read(chunk_name, blob_scratch + copied,
                                      CHUNK_BYTES);
        if (found != (int32_t)part) return EVO_SAVE_CONFLICT;
        copied += part;
    }
    if (copied != length || crc32(blob_scratch, length) != get32(root + 7u))
        return EVO_SAVE_CONFLICT;
    if (destination) {
        uint8_t *out = (uint8_t *)destination;
        for (uint32_t at = 0; at < length; ++at) out[at] = blob_scratch[at];
    }
    return (int32_t)length;
}

int32_t evo_save_blob_write(const char *base, const void *data,
                            uint32_t length) {
    uint32_t base_bytes = 0;
    if (!valid_base(base, &base_bytes) || length > EVO_SAVE_BLOB_MAX_BYTES ||
            (!data && length)) return EVO_SAVE_INVALID;
    uint8_t root[ROOT_BYTES];
    int32_t state = read_root(base, base_bytes, root);
    uint8_t bank = 0;
    if (state == EVO_SAVE_NOT_FOUND) {
        bank = 0;
    } else if (state < 0) {
        return state;
    } else {
        int32_t old = evo_save_blob_read(base, blob_scratch,
                                         sizeof(blob_scratch));
        if (old < 0) return old;
        const uint8_t *bytes = (const uint8_t *)data;
        if ((uint32_t)old == length) {
            uint32_t same = 1;
            for (uint32_t at = 0; at < length; ++at)
                same &= blob_scratch[at] == bytes[at];
            if (same) return EVO_SAVE_UNCHANGED;
        }
        bank = (uint8_t)(1u - root[4]);
    }
    const uint8_t *bytes = (const uint8_t *)data;
    for (uint32_t chunk = 0; chunk < CHUNKS && chunk * CHUNK_BYTES < length;
         ++chunk) {
        uint32_t part = length - chunk * CHUNK_BYTES;
        if (part > CHUNK_BYTES) part = CHUNK_BYTES;
        char chunk_name[8];
        name(chunk_name, base, base_bytes, bank ? 'B' : 'A',
             (char)('A' + chunk));
        int32_t written = evo_save_write(chunk_name,
                                          bytes + chunk * CHUNK_BYTES, part);
        if (written < 0) return written;
        uint8_t check[CHUNK_BYTES];
        if (evo_save_read(chunk_name, check, sizeof(check)) != (int32_t)part)
            return EVO_SAVE_FLASH_ERROR;
        for (uint32_t at = 0; at < part; ++at)
            if (check[at] != bytes[chunk * CHUNK_BYTES + at])
                return EVO_SAVE_FLASH_ERROR;
    }
    root[0] = 'E'; root[1] = 'V'; root[2] = 'B';
    root[3] = (uint8_t)('0' + EVO_SAVE_BLOB_FORMAT_VERSION);
    root[4] = bank;
    root[5] = (uint8_t)length;
    root[6] = (uint8_t)(length >> 8);
    put32(root + 7u, crc32(bytes, length));
    char root_name[8];
    name(root_name, base, base_bytes, 'M', 0);
    int32_t published = evo_save_write(root_name, root, ROOT_BYTES);
    if (published < 0) return published;
    int32_t observed = evo_save_blob_read(base, blob_scratch,
                                          sizeof(blob_scratch));
    if (observed != (int32_t)length) return EVO_SAVE_FLASH_ERROR;
    for (uint32_t at = 0; at < length; ++at)
        if (blob_scratch[at] != bytes[at]) return EVO_SAVE_FLASH_ERROR;
    return EVO_SAVE_WRITTEN;
}
