/* Emulator-only Archive stage decoder for OS 7.1.0.4421.
 * Without EVO_STAGE_EXECUTE this is read-only. The opt-in path calls the
 * checked stage from a stack buffer; the stage itself may write flash.
 */
#include <stdint.h>

#ifndef EVO_STAGE_WORD0
#error EVO_STAGE_WORD0 is required
#endif
#ifndef EVO_STAGE_WORD1
#error EVO_STAGE_WORD1 is required
#endif
#ifndef EVO_STAGE_WORD2
#error EVO_STAGE_WORD2 is required
#endif
#ifndef EVO_STAGE_WORD3
#error EVO_STAGE_WORD3 is required
#endif
#ifndef EVO_STAGE_NAME_LENGTH
#error EVO_STAGE_NAME_LENGTH is required
#endif
#ifndef EVO_STAGE_ASCII_WORD0
#error EVO_STAGE_ASCII_WORD0 is required
#endif
#ifndef EVO_STAGE_ASCII_WORD1
#error EVO_STAGE_ASCII_WORD1 is required
#endif
#ifndef EVO_STAGE_RECORD_LENGTH
#error EVO_STAGE_RECORD_LENGTH is required
#endif
#ifndef EVO_STAGE_PAYLOAD_LENGTH
#error EVO_STAGE_PAYLOAD_LENGTH is required
#endif
#ifndef EVO_STAGE_PAYLOAD_FNV
#error EVO_STAGE_PAYLOAD_FNV is required
#endif

#define TAG(value) (((value) << 1) | 1u)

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

    uint32_t cursor = 0x00ffffd4u, found = 0u;
    for (uint32_t n = 0; n < 64u; ++n) {
        volatile const uint32_t *h = (volatile const uint32_t *)(uintptr_t)cursor;
        if (h[0] == 0xffffffffu) break;
        uint32_t length = h[4], padded = (length + 3u) & ~3u;
        if (h[0] != 0x23455432u || length == 0u ||
                cursor < 0x0068002cu || padded > cursor - 0x0068002cu)
            return TAG(45);
        if (h[7] == EVO_STAGE_WORD0 && h[8] == EVO_STAGE_WORD1 &&
                h[9] == EVO_STAGE_WORD2 && h[10] == EVO_STAGE_WORD3) {
            if (found || h[3] != 17u || length != EVO_STAGE_RECORD_LENGTH ||
                    h[6] != EVO_STAGE_NAME_LENGTH * 2u ||
                    *(volatile const uint8_t *)(uintptr_t)(cursor + 4u) != 255u)
                return TAG(46);
            found = cursor;
        }
        cursor -= padded + 44u;
    }
    if (!found) return TAG(47);

    volatile const uint8_t *data = (volatile const uint8_t *)(uintptr_t)
        (found - ((EVO_STAGE_RECORD_LENGTH + 3u) & ~3u));
    volatile const uint32_t *words = (volatile const uint32_t *)data;
    if (words[0] != 1u || words[1] != 0x1101u || words[2] != 0x113u ||
            words[3] != EVO_STAGE_RECORD_LENGTH - 8u ||
            words[4] != EVO_STAGE_NAME_LENGTH)
        return TAG(48);
    for (uint32_t i = 0u; i < EVO_STAGE_NAME_LENGTH; ++i) {
        uint32_t expected = i < 4u ?
            (EVO_STAGE_ASCII_WORD0 >> (i * 8u)) & 255u :
            (EVO_STAGE_ASCII_WORD1 >> ((i - 4u) * 8u)) & 255u;
        if (data[20u + i] != expected) return TAG(48);
    }
    uint32_t source_tag_at = 21u + EVO_STAGE_NAME_LENGTH;
    if (data[20u + EVO_STAGE_NAME_LENGTH] != 0u)
        return TAG(48);
    uint32_t source_tag = (uint32_t)data[source_tag_at] |
        ((uint32_t)data[source_tag_at + 1u] << 8) |
        ((uint32_t)data[source_tag_at + 2u] << 16) |
        ((uint32_t)data[source_tag_at + 3u] << 24);
    uint32_t source_length = EVO_STAGE_RECORD_LENGTH - source_tag_at - 5u;
    if (source_tag != (0x02000000u | source_length) ||
            data[EVO_STAGE_RECORD_LENGTH - 1u] != 0u)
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
#ifdef EVO_STAGE_EXECUTE
    uint8_t code[EVO_STAGE_PAYLOAD_LENGTH] __attribute__((aligned(4)));
#endif
    for (uint32_t i = 0u; i < EVO_STAGE_PAYLOAD_LENGTH; ++i) {
        if (at + 4u > source_length || source[at++] != '\\' ||
                source[at++] != 'x')
            return TAG(50);
        uint32_t hi = hex(source + at++), lo = hex(source + at++);
        if (hi > 15u || lo > 15u) return TAG(50);
        uint32_t value = (hi << 4) | lo;
        fnv = (fnv ^ value) * 0x01000193u;
#ifdef EVO_STAGE_EXECUTE
        code[i] = (uint8_t)value;
#endif
    }
    if (at >= source_length || source[at++] != 39u)
        return TAG(50);
    if (at < source_length && source[at] == '\r') ++at;
    if (at + 1u != source_length || source[at] != '\n')
        return TAG(50);
    if (fnv != EVO_STAGE_PAYLOAD_FNV) return TAG(51);
#ifdef EVO_STAGE_EXECUTE
    __asm volatile ("dsb\n\tisb" ::: "memory");
    /* Keep this frame and its code buffer alive while the stage runs. */
    volatile uint32_t result = ((uint32_t (*)(void *, uint32_t, uint32_t))
            ((uintptr_t)code | 1u))(0, 0u, 0u);
    return result;
#else
    return TAG(42);
#endif
}
