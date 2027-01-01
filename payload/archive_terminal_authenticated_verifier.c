/* Experimental read-only EVJRNL2 verifier; host-seeded emulator only. */
#include <stdint.h>

#ifndef EVO_TEMPLATE_BYTES
#error EVO_TEMPLATE_BYTES is required
#endif
#ifndef EVO_FNV_DIGITS_AT
#error EVO_FNV_DIGITS_AT is required
#endif
#ifndef EVO_GUARD_COUNT
#error EVO_GUARD_COUNT is required
#endif

#define E_BYTES 32768u
#define TEMPLATE_AT 12288u
#define TABLE_AT 20800u
#define K_AT 21440u
#define C_SHA_AT 21700u
#define C_TAIL_AT 21732u

static inline uint32_t word(uint32_t p) { return *(volatile uint32_t *)p; }
static inline uint16_t half(uint32_t p) { return *(volatile uint16_t *)p; }
static inline uint8_t byte(uint32_t p) { return *(volatile uint8_t *)p; }

typedef struct {
    uint32_t h[8];
    uint64_t bytes;
    uint8_t block[64];
    uint32_t used;
    uint32_t k;
} Sha;

static __attribute__((always_inline)) inline uint32_t rotate(uint32_t x, uint32_t n) {
    return x >> n | x << (32u - n);
}

static __attribute__((always_inline)) inline void sha_block(Sha *s) {
    uint32_t w[64];
    for (uint32_t i = 0; i < 16; ++i) {
        const uint8_t *p = s->block + 4u * i;
        w[i] = (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 |
               (uint32_t)p[2] << 8 | p[3];
    }
    for (uint32_t i = 16; i < 64; ++i) {
        uint32_t a = w[i - 15], b = w[i - 2];
        w[i] = w[i - 16] + (rotate(a, 7) ^ rotate(a, 18) ^ a >> 3) +
               w[i - 7] + (rotate(b, 17) ^ rotate(b, 19) ^ b >> 10);
    }
    uint32_t a = s->h[0], b = s->h[1], c = s->h[2], d = s->h[3];
    uint32_t e = s->h[4], f = s->h[5], g = s->h[6], h = s->h[7];
    for (uint32_t i = 0; i < 64; ++i) {
        uint32_t t1 = h + (rotate(e, 6) ^ rotate(e, 11) ^ rotate(e, 25)) +
                      (e & f ^ ~e & g) + word(s->k + 4u * i) + w[i];
        uint32_t t2 = (rotate(a, 2) ^ rotate(a, 13) ^ rotate(a, 22)) +
                      (a & b ^ a & c ^ b & c);
        h = g; g = f; f = e; e = d + t1;
        d = c; c = b; b = a; a = t1 + t2;
    }
    s->h[0] += a; s->h[1] += b; s->h[2] += c; s->h[3] += d;
    s->h[4] += e; s->h[5] += f; s->h[6] += g; s->h[7] += h;
}

static __attribute__((always_inline)) inline void sha_init(Sha *s, uint32_t k) {
    s->h[0] = 0x6a09e667u; s->h[1] = 0xbb67ae85u;
    s->h[2] = 0x3c6ef372u; s->h[3] = 0xa54ff53au;
    s->h[4] = 0x510e527fu; s->h[5] = 0x9b05688cu;
    s->h[6] = 0x1f83d9abu; s->h[7] = 0x5be0cd19u;
    s->bytes = 0; s->used = 0; s->k = k;
}

static __attribute__((always_inline)) inline void sha_byte(Sha *s, uint8_t value) {
    s->block[s->used++] = value;
    ++s->bytes;
    if (s->used == 64u) {
        sha_block(s);
        s->used = 0;
    }
}

static __attribute__((always_inline)) inline void sha_finish(Sha *s, uint8_t out[32]) {
    uint64_t bits = s->bytes << 3;
    sha_byte(s, 0x80u);
    while (s->used != 56u)
        sha_byte(s, 0);
    for (uint32_t i = 0; i < 8; ++i)
        sha_byte(s, (uint8_t)(bits >> (56u - 8u * i)));
    for (uint32_t i = 0; i < 8; ++i)
        for (uint32_t j = 0; j < 4; ++j)
            out[i * 4u + j] = (uint8_t)(s->h[i] >> (24u - 8u * j));
}

static __attribute__((always_inline)) inline uint32_t fnv(uint32_t at, uint32_t size,
                                                            uint32_t status_at) {
    uint32_t value = 2166136261u;
    for (uint32_t i = 0; i < size; ++i) {
        uint8_t item = at + i == status_at ? 255u : byte(at + i);
        value = (value ^ item) * 16777619u;
    }
    return value;
}

uint32_t evo_entry(void) {
    uint32_t self = word(0x2014063cu);
    uint32_t cursor = 0x00ffffd4u, journal = 0, old = 0;
    uint32_t journals = 0, olds = 0, selected = 0;
    for (uint32_t n = 0; n < 64; ++n) {
        if (cursor < 0x00680000u || cursor > 0x00ffffd4u)
            return 0xb1u;
        uint32_t magic = word(cursor);
        if (magic == 0xffffffffu)
            break;
        if (magic != 0x23455432u)
            return 0xb1u;
        uint32_t size = word(cursor + 16u);
        if (!size || size > 0x00900000u || size + 44u > cursor - 0x00680000u)
            return 0xb1u;
        if (cursor == self) {
            if (byte(cursor + 4u) != 255u || size != E_BYTES)
                return 0xb1u;
            ++selected;
        }
        if (half(cursor + 28u) == 0xe804u && half(cursor + 30u) == 0xe815u &&
            half(cursor + 32u) == 0xe809u && half(cursor + 34u) == 0xe80eu &&
            half(cursor + 36u) == 0xe814u && half(cursor + 38u) == 0xe811u &&
            half(cursor + 40u) == 0u) {
            if (++journals != 1u || byte(cursor + 4u) != 255u ||
                word(cursor + 12u) != 17u || size != 1064u)
                return 0xb2u;
            journal = cursor;
        }
        if (half(cursor + 28u) == 0xe806u && half(cursor + 30u) == 0xe802u &&
            half(cursor + 32u) == 0xe805u && half(cursor + 34u) == 0xe808u &&
            half(cursor + 36u) == 0xe817u && half(cursor + 38u) == 0xe802u) {
            if (++olds != 1u || byte(cursor + 4u) != 0u || size != 6144u)
                return 0xb2u;
            old = cursor;
        }
        cursor -= ((size + 3u) & ~3u) + 44u;
        if (n == 63u)
            return 0xb1u;
    }
    if (selected != 1u || journals != 1u || olds != 1u ||
        self != EVO_E_HEADER || journal != EVO_J_HEADER || old != EVO_OLD_HEADER ||
        journal + 44u != self - E_BYTES)
        return 0xb2u;
    uint32_t c_head = journal - 1064u - 44u;
    if (c_head != EVO_C_HEADER || c_head < 0x00680000u + 14080u ||
        word(c_head) != 0xffffffffu)
        return 0xb2u;
    uint32_t e_data = self - E_BYTES;
    uint32_t inner = journal - 1064u + 36u;
    if (word(inner) != 0x524a5645u || word(inner + 4u) != 0x00324c4eu ||
        word(inner + 8u) != 2u || word(inner + 12u) != 43u)
        return 0xb2u;
    uint32_t crc = 0xffffffffu;
    for (uint32_t i = 0; i < 48u; ++i) {
        crc ^= byte(inner + i);
        for (uint32_t bit = 0; bit < 8u; ++bit)
            crc = crc >> 1 ^ (0xedb88320u & (0u - (crc & 1u)));
    }
    if ((crc ^ 0xffffffffu) != word(inner + 48u))
        return 0xb2u;
    for (uint32_t i = 52u; i < 64u; ++i)
        if (byte(inner + i) != 0u)
            return 0xb2u;
    for (uint32_t i = 64u + 43u * 8u; i < 1024u; ++i)
        if (byte(inner + i) != 255u)
            return 0xb2u;
    uint32_t self_fnv = fnv(e_data, E_BYTES, 0u);
    for (uint32_t i = 0; i < EVO_GUARD_COUNT; ++i) {
        uint32_t row = e_data + TABLE_AT + i * 12u;
        uint32_t at = word(row), length = word(row + 4u), expected = word(row + 8u);
        if (!length || at < 0x00680000u || at > 0x01000000u ||
            length > 0x01000000u - at)
            return 0xb2u;
        if (at == e_data && length == E_BYTES) {
            if (expected != 0u)
                return 0xb2u;
            continue;
        }
        uint32_t status_at = at == old && length == 44u ? old + 4u : 0u;
        if (fnv(at, length, status_at) != expected)
            return 0xb3u;
    }
    for (uint32_t i = 0; i < 40u; ++i)
        if (byte(c_head + 4u + i) != byte(e_data + C_TAIL_AT + i))
            return 0xb3u;
    Sha s;
    uint8_t result[32];
    uint32_t k = e_data + K_AT;
    sha_init(&s, k);
    for (uint32_t i = 0; i < 14080u; ++i)
        sha_byte(&s, byte(c_head - 14080u + i));
    sha_finish(&s, result);
    for (uint32_t i = 0; i < 32u; ++i)
        if (result[i] != byte(e_data + C_SHA_AT + i))
            return 0xb3u;
    sha_init(&s, k);
    for (uint32_t i = 0; i < EVO_TEMPLATE_BYTES; ++i) {
        uint8_t value = byte(e_data + TEMPLATE_AT + i);
        if (i >= EVO_FNV_DIGITS_AT && i < EVO_FNV_DIGITS_AT + 8u) {
            uint32_t shift = 28u - (i - EVO_FNV_DIGITS_AT) * 4u;
            uint8_t nibble = (uint8_t)(self_fnv >> shift & 15u);
            value = (uint8_t)(nibble < 10u ? '0' + nibble : 'a' + nibble - 10u);
        }
        sha_byte(&s, value);
    }
    sha_finish(&s, result);
    for (uint32_t i = 0; i < 32u; ++i)
        if (result[i] != byte(inner + 16u + i))
            return 0xb4u;
    for (uint32_t slot = 0; slot < 43u; ++slot) {
        sha_init(&s, k);
        for (uint32_t i = 0; i < 8u; ++i)
            sha_byte(&s, byte(inner + i));
        for (uint32_t i = 0; i < 32u; ++i)
            sha_byte(&s, result[i]);
        for (uint32_t i = 0; i < 4u; ++i)
            sha_byte(&s, (uint8_t)(slot >> (8u * i)));
        uint8_t token[32];
        sha_finish(&s, token);
        for (uint32_t i = 0; i < 8u; ++i)
            if (token[i] != byte(inner + 64u + slot * 8u + i))
                return 0xb5u;
    }
    return 0xefu;
}
