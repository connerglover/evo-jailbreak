/* Emulator-only first-Home recovery trial for stages 0 and 12.
 * Both stages are decoded from active Archive Python records and run from a
 * stack buffer only after their exact source length and fingerprint match.
 */
#include <stdint.h>

#ifndef EVO_STAGE0_WORD0
#error stage metadata is required
#endif
#ifndef EVO_STAGE12_WORD0
#error stage metadata is required
#endif
#ifndef EVO_STAGE0_BLOCK_FNV
#error stage-0 data fingerprint is required
#endif

#define TAG(value) (((value) << 1) | 1u)
#define STAGED_BYTES 6144u
#define BUFFER_BYTES 1400u

static inline __attribute__((always_inline)) uint32_t hex(
        volatile const uint8_t *at) {
    uint32_t c = *at;
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10u;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10u;
    return 256u;
}

uint32_t evo_entry(void *self, uint32_t nargs, uint32_t nkw) {
    (void)self;
    (void)nargs;
    (void)nkw;
    if (*(volatile const uint32_t *)0x00382504u != 0xf0002500u ||
            *(volatile const uint32_t *)0x00384a5cu != 0xb08db5f0u)
        return TAG(44);

    uint8_t code[BUFFER_BYTES] __attribute__((aligned(4)));
    for (uint32_t pass = 0u; pass < 2u; ++pass) {
        uint32_t word0 = pass ? EVO_STAGE12_WORD0 : EVO_STAGE0_WORD0;
        uint32_t word1 = pass ? EVO_STAGE12_WORD1 : EVO_STAGE0_WORD1;
        uint32_t word2 = pass ? EVO_STAGE12_WORD2 : EVO_STAGE0_WORD2;
        uint32_t word3 = pass ? EVO_STAGE12_WORD3 : EVO_STAGE0_WORD3;
        uint32_t ascii0 = pass ? EVO_STAGE12_ASCII_WORD0 : EVO_STAGE0_ASCII_WORD0;
        uint32_t ascii1 = pass ? EVO_STAGE12_ASCII_WORD1 : EVO_STAGE0_ASCII_WORD1;
        uint32_t name_length = pass ? EVO_STAGE12_NAME_LENGTH : EVO_STAGE0_NAME_LENGTH;
        uint32_t record_length = pass ? EVO_STAGE12_RECORD_LENGTH : EVO_STAGE0_RECORD_LENGTH;
        uint32_t payload_length = pass ? EVO_STAGE12_PAYLOAD_LENGTH : EVO_STAGE0_PAYLOAD_LENGTH;
        uint32_t payload_fnv = pass ? EVO_STAGE12_PAYLOAD_FNV : EVO_STAGE0_PAYLOAD_FNV;
        if (payload_length < 64u || payload_length > BUFFER_BYTES)
            return TAG(48);

        uint32_t cursor = 0x00ffffd4u, found = 0u, free = 0u;
        for (uint32_t n = 0u; n < 64u; ++n) {
            volatile const uint32_t *h = (volatile const uint32_t *)(uintptr_t)cursor;
            if (h[0] == 0xffffffffu) {
                free = cursor;
                break;
            }
            uint32_t length = h[4], padded = (length + 3u) & ~3u;
            if (h[0] != 0x23455432u || length == 0u ||
                    cursor < 0x0068002cu || padded > cursor - 0x0068002cu)
                return TAG(45);
            if (h[7] == word0 && h[8] == word1 && h[9] == word2 && h[10] == word3) {
                if (found || h[3] != 17u || length != record_length ||
                        h[6] != name_length * 2u ||
                        *(volatile const uint8_t *)(uintptr_t)(cursor + 4u) != 255u)
                    return TAG(46);
                found = cursor;
            }
            cursor -= padded + 44u;
        }
        if (!found || !free || free < 0x00680000u + STAGED_BYTES + 44u)
            return TAG(47);

        volatile const uint8_t *data = (volatile const uint8_t *)(uintptr_t)
            (found - ((record_length + 3u) & ~3u));
        volatile const uint32_t *words = (volatile const uint32_t *)data;
        if (words[0] != 1u || words[1] != 0x1101u || words[2] != 0x113u ||
                words[3] != record_length - 8u || words[4] != name_length)
            return TAG(48);
        for (uint32_t i = 0u; i < name_length; ++i) {
            uint32_t expected = i < 4u ?
                (ascii0 >> (i * 8u)) & 255u :
                (ascii1 >> ((i - 4u) * 8u)) & 255u;
            if (data[20u + i] != expected) return TAG(48);
        }
        if (data[20u + name_length] != 0u) return TAG(48);
        uint32_t source_tag_at = 21u + name_length;
        uint32_t source_tag = (uint32_t)data[source_tag_at] |
            ((uint32_t)data[source_tag_at + 1u] << 8) |
            ((uint32_t)data[source_tag_at + 2u] << 16) |
            ((uint32_t)data[source_tag_at + 3u] << 24);
        uint32_t source_length = record_length - source_tag_at - 5u;
        if (source_tag != (0x02000000u | source_length) ||
                data[record_length - 1u] != 0u)
            return TAG(48);
        volatile const uint8_t *source = data + source_tag_at + 4u;
        uint32_t at = 0u;
        while (at < source_length && source[at] != '\n') ++at;
        if (at == source_length || at > 100u) return TAG(49);
        ++at;
        if (at + 13u > source_length ||
                source[at++] != 'P' || source[at++] != 'A' ||
                source[at++] != 'Y' || source[at++] != 'L' ||
                source[at++] != 'O' || source[at++] != 'A' ||
                source[at++] != 'D' || source[at++] != ' ' ||
                source[at++] != '=' || source[at++] != ' ' ||
                source[at++] != 'b' || source[at++] != 39u)
            return TAG(49);
        uint32_t fnv = 0x811c9dc5u;
        for (uint32_t i = 0u; i < payload_length; ++i) {
            if (at + 4u > source_length || source[at++] != '\\' ||
                    source[at++] != 'x')
                return TAG(50);
            uint32_t hi = hex(source + at++), lo = hex(source + at++);
            if (hi > 15u || lo > 15u) return TAG(50);
            uint32_t value = (hi << 4) | lo;
            fnv = (fnv ^ value) * 0x01000193u;
            code[i] = (uint8_t)value;
        }
        if (at >= source_length || source[at++] != 39u)
            return TAG(50);
        if (at < source_length && source[at] == '\r') ++at;
        if (at + 1u != source_length || source[at] != '\n' ||
                fnv != payload_fnv)
            return TAG(51);

        uint32_t first_complete = 0u;
        if (pass == 0u) {
            uint32_t first = free - STAGED_BYTES;
            uint32_t first_fnv = 0x811c9dc5u;
            for (uint32_t i = 0u; i < 256u; ++i)
                first_fnv = (first_fnv ^
                    *(volatile const uint8_t *)(uintptr_t)(first + i)) * 0x01000193u;
            first_complete = first_fnv == EVO_STAGE0_BLOCK_FNV;
        }
        __asm volatile ("dsb\n\tisb" ::: "memory");
        volatile uint32_t result = ((uint32_t (*)(void *, uint32_t, uint32_t))
                ((uintptr_t)code | 1u))(0, 0u, 0u);
        if (result != TAG(42)) return result;
        if (pass == 0u && !first_complete) return TAG(42);
    }
    return TAG(42);
}
