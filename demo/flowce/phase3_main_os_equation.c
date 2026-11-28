/* OS 7.1.0.4421 Y-equation reader. Trial-only, limited token vocabulary. */
#include <stdint.h>

#define RAM_START 0x20000000u
#define RAM_END 0x20180000u
#define MAX_WORDS 256u

static unsigned char ce_equation[MAX_WORDS];
volatile unsigned evo_os_equation_read_hits;
volatile unsigned evo_os_equation_unsupported_tokens;

static uint16_t half(const uint8_t *p) {
    return (uint16_t)p[0] | ((uint16_t)p[1] << 8);
}

static uint32_t word(const uint8_t *p) {
    return (uint32_t)half(p) | ((uint32_t)half(p + 2) << 16);
}

static int in_ram(uintptr_t address, unsigned size) {
    return address >= RAM_START && address <= RAM_END && size <= RAM_END - address;
}

static int ce_token(uint16_t token) {
    if (token >= 0xe401u && token <= 0xe40au)
        return '0' + token - 0xe401u;
    switch (token) {
    case 0xe817u: return 'X';
    case 0xe42cu: return 0xf0; /* exponent */
    case 0xe428u: return 0x70; /* + */
    case 0xe429u: return 0x71; /* - */
    case 0xe42au: return 0x82; /* * */
    case 0xe42bu: case 0xe6c2u: return 0x83; /* / */
    case 0xe410u: return 0x10; /* ( */
    case 0xe411u: return 0x11; /* ) */
    case 0xe40bu: return 0x3a; /* decimal point */
    case 0xe417u: return 0x2b; /* comma */
    case 0xe43fu: return 0xc2; /* sin( */
    case 0xe441u: return 0xc4; /* cos( */
    case 0xe443u: return 0xc6; /* tan( */
    case 0xe43bu: return 0xbe; /* ln( */
    default: return -1;
    }
}

/* Evo's log10 template stores log(argument,10). CE uses one log10( token. */
static int ce_log10(const uint8_t *tokens, unsigned words,
                    unsigned *index, unsigned *output) {
    unsigned start = *index;
    if (start + 5u >= words || half(tokens + (start + 1u) * 2u) != 0xe410u)
        return 0;
    /* The log token supplies one open parenthesis. The first explicit
     * opener belongs to Evo's hidden base template, so omit it. */
    unsigned depth = 1;
    unsigned comma = start + 2u;
    for (; comma + 3u < words; ++comma) {
        uint16_t token = half(tokens + comma * 2u);
        if (token == 0xe410u) ++depth;
        else if (token == 0xe411u) {
            if (!depth) return 0;
            --depth;
        } else if (token == 0xe417u && !depth) break;
    }
    if (comma + 3u >= words || comma == start + 2u ||
        half(tokens + (comma + 1u) * 2u) != 0xe402u ||
        half(tokens + (comma + 2u) * 2u) != 0xe401u ||
        half(tokens + (comma + 3u) * 2u) != 0xe411u)
        return 0;
    unsigned write = *output;
    if (write + comma - start - 1u > MAX_WORDS) return 0;
    ce_equation[write++] = 0xc0u;
    for (unsigned j = start + 2u; j < comma; ++j) {
        int translated = ce_token(half(tokens + j * 2u));
        if (translated < 0) return 0;
        ce_equation[write++] = (unsigned char)translated;
    }
    *output = write;
    *index = comma + 3u;
    return 1;
}

int evo_os_equation_read(const char *name, const unsigned char **data, int *length) {
    if (!name || name[0] != '^' || (unsigned char)name[1] < 0x10u ||
        (unsigned char)name[1] > 0x18u || name[2])
        return 0;
    uint16_t os_name[2] = {
        (uint16_t)(0xe840u + (unsigned char)name[1] - 0x10u), 0
    };
    typedef void *(*lookup_fn)(const uint16_t *, unsigned);
    lookup_fn lookup = (lookup_fn)(uintptr_t)0x004578e1u;
    const uint8_t *const *handle = (const uint8_t *const *)lookup(os_name, 9u);
    if (!in_ram((uintptr_t)handle, sizeof(*handle))) return 0;
    const uint8_t *object = *handle;
    if (!in_ram((uintptr_t)object, 0x2cu)) return 0;
    if (word(object + 0x18) != os_name[0]) return 0;
    unsigned words = word(object + 0x28);
    if (!words || words > MAX_WORDS ||
        !in_ram((uintptr_t)object + 0x2cu, words * 2u)) return 0;
    const uint8_t *tokens = object + 0x2c;
    if (half(tokens + (words - 1u) * 2u) != 0) return 0;
    unsigned output = 0;
    for (unsigned i = 0; i + 1u < words; ++i) {
        uint16_t token = half(tokens + i * 2u);
        if (token == 0xe43du) {
            if (!ce_log10(tokens, words, &i, &output)) {
                ++evo_os_equation_unsupported_tokens;
                return 0;
            }
            continue;
        }
        int translated = ce_token(token);
        if (translated < 0) {
            ++evo_os_equation_unsupported_tokens;
            return 0;
        }
        ce_equation[output++] = (unsigned char)translated;
    }
    if (data) *data = ce_equation;
    if (length) *length = (int)output;
    ++evo_os_equation_read_hits;
    return 1;
}
