/* Disposable read-only first-Home structural probe. Not an installer. */
#include <stdint.h>

static inline uint32_t word(uint32_t at) { return *(volatile uint32_t *)at; }
static inline uint16_t half(uint32_t at) { return *(volatile uint16_t *)at; }
static inline uint8_t byte(uint32_t at) { return *(volatile uint8_t *)at; }

static __attribute__((always_inline)) inline uint32_t fnv(uint32_t at, uint32_t size) {
    uint32_t value = 2166136261u;
    for (uint32_t i = 0; i < size; ++i)
        value = (value ^ byte(at + i)) * 16777619u;
    return value;
}

/* Marker values are deliberately diagnostic only. No flash write is present. */
uint32_t evo_entry(void) {
    const uint32_t self = word(0x2014063cu);
    uint32_t cursor = 0x00ffffd4u, journal = 0, old = 0;
    uint32_t journals = 0, olds = 0, seen_self = 0;
    for (uint32_t n = 0; n < 64; ++n) {
        if (cursor < 0x00680000u || cursor > 0x00ffffd4u)
            return 0xd1u;
        uint32_t magic = word(cursor);
        if (magic == 0xffffffffu)
            break;
        if (magic != 0x23455432u)
            return 0xd2u;
        uint32_t size = word(cursor + 16);
        if (!size || size > 0x00900000u || size + 44u > cursor - 0x00680000u)
            return 0xd3u;
        if (cursor == self) {
            if (byte(cursor + 4) != 255u || size != 12288u)
                return 0xd4u;
            seen_self = 1;
        }
        /* EVJOUR: seven Archive letter tokens and 1024-byte inner payload. */
        if (half(cursor + 28) == 0xe804u && half(cursor + 30) == 0xe815u &&
            half(cursor + 32) == 0xe809u && half(cursor + 34) == 0xe80eu &&
            half(cursor + 36) == 0xe814u && half(cursor + 38) == 0xe811u &&
            half(cursor + 40) == 0u) {
            if (++journals != 1u || byte(cursor + 4) != 255u ||
                word(cursor + 12) != 17u || size != 1064u)
                return 0xd5u;
            journal = cursor;
        }
        /* GCFIXC: one retired old record; staged new header has erased magic. */
        if (half(cursor + 28) == 0xe806u && half(cursor + 30) == 0xe802u &&
            half(cursor + 32) == 0xe805u && half(cursor + 34) == 0xe808u &&
            half(cursor + 36) == 0xe817u && half(cursor + 38) == 0xe802u) {
            if (++olds != 1u || byte(cursor + 4) != 0u || size != 6144u)
                return 0xd6u;
            old = cursor;
        }
        cursor -= ((size + 3u) & ~3u) + 44u;
        if (n == 63u)
            return 0xd7u;
    }
    if (!seen_self || journals != 1u || olds != 1u)
        return 0xd8u;
    if (journal + 44u != self - 12288u)
        return 0xdfu;
    uint32_t inner = journal - 1064u + 36u;
    if (word(inner) != 0x524a5645u || word(inner + 4u) != 0x00324c4eu ||
        word(inner + 8u) != 2u || word(inner + 12u) != 43u)
        return 0xd9u;
    /* Prefix CRC is a format check. It does not authenticate the binding. */
    uint32_t crc = 0xffffffffu;
    for (uint32_t i = 0; i < 48u; ++i) {
        crc ^= byte(inner + i);
        for (uint32_t bit = 0; bit < 8u; ++bit)
            crc = crc >> 1 ^ (0xedb88320u & (0u - (crc & 1u)));
    }
    if ((crc ^ 0xffffffffu) != word(inner + 48u))
        return 0xdau;
    for (uint32_t i = 52u; i < 64u; ++i)
        if (byte(inner + i) != 0u)
            return 0xdbu;
    for (uint32_t i = 0; i < 43u; ++i) {
        uint32_t slot = inner + 64u + 8u * i;
        if (word(slot) == 0xffffffffu || word(slot + 4u) == 0xffffffffu)
            return 0xdcu;
    }
    for (uint32_t i = 64u + 43u * 8u; i < 1024u; ++i)
        if (byte(inner + i) != 255u)
            return 0xddu;
    uint32_t new_head = journal - 1064u - 44u;
    if (new_head < 0x00680000u + 14080u)
        return 0xdfu;
    if (word(new_head) != 0xffffffffu ||
        fnv(new_head + 4u, 40u) != EVO_C_TAIL_FNV ||
        fnv(new_head - 14080u, 14080u) != EVO_C_DATA_FNV)
        return 0xdeu;
    if (old == new_head)
        return 0xdfu;
    return 0xeeu;
}
