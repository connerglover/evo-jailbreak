#include <stdint.h>
#include <stddef.h>

#define SLOT ((volatile uint32_t *)0x200a75e0u)
#define RECORD ((volatile uint32_t *)0x2009c7a0u)
#define META ((volatile uint32_t *)0x2009c780u)
#define ARENA ((volatile uint32_t *)0x200ab000u)
#define ARENA_BYTES 4096u
#define MAX_DATA_BYTES 1024u
#define ORIGINAL 0x00674390u
#define MAGIC 0x324f5645u /* EVO2 */
#define GUARD 0x32505645u /* EVP2 */

static uint32_t word(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static uint32_t hash(const uint8_t *p, uint32_t n) {
    uint32_t h = 2166136261u;
    for (uint32_t i = 0; i < n; ++i) h = (h ^ p[i]) * 16777619u;
    return h;
}

static void clear_words(volatile uint32_t *p, uint32_t n) {
    for (uint32_t i = 0; i < n; ++i) p[i] = 0;
}

static const uint8_t *find_part(void) {
    const uint8_t *found = 0;
    for (uint32_t at = 0x00680000u; at + 64u <= 0x01000000u; at += 4) {
        const uint8_t *candidate = (const uint8_t *)at;
        if (word(candidate) != MAGIC || word(candidate + 4) != 1u) continue;
        uint32_t size = word(candidate + 16);
        if (size == 0 || size > MAX_DATA_BYTES || at + 64u + size > 0x01000000u ||
            word(candidate + 48) != 64u + size ||
            hash(candidate + 64, size) != word(candidate + 36)) continue;
        if (found) return 0;
        found = candidate;
    }
    return found;
}

int loader_main(void) {
    if (*SLOT == (uint32_t)RECORD) {
        if (ARENA[(ARENA_BYTES / 4) - 1] != GUARD ||
            META[5] != GUARD || RECORD[3] != ARENA[(ARENA_BYTES / 4) - 2])
            return 1;
#if defined(EVO_OWNED_ARENA_PROBE) || defined(EVO_ANGLE_MODE_PROBE) || defined(EVO_CALLBACK_LIFETIME_PROBE)
        uint32_t probe_result = *(volatile uint32_t *)0x2009c798u;
        *(volatile uint32_t *)0x2009c798u = 0;
#endif
        *SLOT = ORIGINAL;
        clear_words(META, 16);
        clear_words(ARENA, ARENA_BYTES / 4);
#ifdef EVO_ANGLE_MODE_PROBE
        return probe_result >= 91u && probe_result <= 94u ?
               2u * probe_result + 1u : 1u;
#elif defined(EVO_OWNED_ARENA_PROBE)
        return probe_result == 91u ? 183 : 1;
#elif defined(EVO_CALLBACK_LIFETIME_PROBE)
        return probe_result == 95u ? 191 : 1;
#else
        return 191; // Python integer 95
#endif
    }
    if (*SLOT != ORIGINAL) return 1;
    const uint8_t *part = find_part();
    if (!part || word(part) != MAGIC || word(part + 4) != 1u) return 1;
    uint32_t code_len = word(part + 8);
    uint32_t code_hash = word(part + 12);
    uint32_t data_len = word(part + 16);
    uint32_t bss_len = word(part + 20);
    uint32_t ctor = word(part + 24);
    uint32_t reloc_data = word(part + 28);
    uint32_t reloc_code = word(part + 32);
    if (code_len < 32 || code_len > 262144 || data_len == 0 ||
        data_len > MAX_DATA_BYTES || bss_len > 2048 || data_len + bss_len > 3000 ||
        ctor >= code_len || reloc_data < data_len ||
        reloc_data + 4 > data_len + bss_len || reloc_code >= code_len ||
        word(part + 44) != 4421 || word(part + 48) != 64 + data_len ||
        hash(part + 64, data_len) != word(part + 36)) return 1;

    uint32_t first = word(part + 40);
    uint32_t found = 0;
    // The archive is in nonsecure mapped flash. Compare the first word before
    // hashing a candidate; reject duplicates instead of choosing an address.
    for (uint32_t at = 0x00680000u; at + code_len <= 0x01000000u; at += 4) {
        const uint8_t *code = (const uint8_t *)at;
        if (word(code) == first && hash(code, code_len) == code_hash) {
            if (found) return 1;
            found = at;
        }
    }
    if (!found) return 1;
    for (uint32_t i = 0; i < 16; ++i) if (META[i]) return 1;
    for (uint32_t i = 0; i < ARENA_BYTES / 4; ++i) if (ARENA[i]) return 1;

    uint8_t *ram = (uint8_t *)ARENA;
    for (uint32_t i = 0; i < data_len; ++i) ram[i] = part[64 + i];
    for (uint32_t i = 0; i < bss_len; ++i) ram[data_len + i] = 0;
    *(uint32_t *)(ram + reloc_data) = (found + reloc_code) | 1u;
    ARENA[(ARENA_BYTES / 4) - 2] = found | 1u;
    ARENA[(ARENA_BYTES / 4) - 1] = GUARD;

    void (*constructor)(void) = (void (*)(void))((found + ctor) | 1u);
    constructor();
    RECORD[0] = 0xb8;
    RECORD[1] = 0x005c64bau;
    RECORD[2] = 0x006743d1u;
    RECORD[3] = found | 1u;
    RECORD[4] = 0x00674485u;
    META[5] = GUARD;
#if defined(EVO_OWNED_ARENA_PROBE) || defined(EVO_ANGLE_MODE_PROBE)
    *(volatile uint32_t *)0x2009c798u = 0;
#endif
    *SLOT = (uint32_t)RECORD;
    return 85; // Python integer 42
}
