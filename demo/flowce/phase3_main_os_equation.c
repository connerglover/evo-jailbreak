/* OS 7.1.0.4421 Y-equation reader. Trial-only, limited token vocabulary. */
#include <stdint.h>

#define RAM_START 0x20000000u
#define RAM_END 0x20180000u
#define MAX_WORDS 256u

static unsigned char ce_equation[MAX_WORDS];
volatile unsigned evo_os_equation_read_hits;
volatile unsigned evo_os_equation_unsupported_tokens;
volatile unsigned evo_os_equation_write_hits;
volatile unsigned evo_os_equation_write_failures;
volatile unsigned evo_os_equation_mirror_hits;
volatile unsigned evo_os_equation_mirror_failures;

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
    case 0xe42eu: return 0xb0; /* leading negative sign */
    case 0xe42au: return 0x82; /* * */
    case 0xe42bu: case 0xe6c2u: return 0x83; /* / */
    case 0xe40du: return 0xacu; /* pi */
    case 0xe410u: return 0x10; /* ( */
    case 0xe411u: return 0x11; /* ) */
    case 0xe40bu: return 0x3a; /* decimal point */
    case 0xe417u: return 0x2b; /* comma */
    case 0xe43fu: return 0xc2; /* sin( */
    case 0xe440u: return 0xc3; /* asin( */
    case 0xe441u: return 0xc4; /* cos( */
    case 0xe442u: return 0xc5; /* acos( */
    case 0xe443u: return 0xc6; /* tan( */
    case 0xe444u: return 0xc7; /* atan( */
    case 0xe43bu: return 0xbe; /* ln( */
    case 0xe439u: return 0xbc; /* sqrt( */
    default: return -1;
    }
}

static uint16_t os_token(unsigned char token) {
    if (token >= '0' && token <= '9') return (uint16_t)(0xe401u + token - '0');
    switch (token) {
    case 'X': case 'x': return 0xe817u;
    case 0xf0: return 0xe42cu;
    case 0x70: return 0xe428u;
    case 0x71: return 0xe429u;
    case 0xb0: return 0xe42eu; /* leading negative sign */
    case 0x82: return 0xe42au;
    case 0x83: return 0xe42bu;
    case 0xacu: return 0xe40du; /* pi */
    case 0x10: return 0xe410u;
    case 0x11: return 0xe411u;
    case 0x3a: return 0xe40bu;
    case 0x2b: return 0xe417u;
    case 0xc2: return 0xe43fu;
    case 0xc3: return 0xe440u;
    case 0xc4: return 0xe441u;
    case 0xc5: return 0xe442u;
    case 0xc6: return 0xe443u;
    case 0xc7: return 0xe444u;
    case 0xbe: return 0xe43bu;
    case 0xbc: return 0xe439u;
    default: return 0;
    }
}

/* The Y= editor's commit path calls 0x452f48 to resize its token vector.
 * Return 1 on success, 0 if no OS slot is available (private fallback), and
 * -1 on invalid/unsupported content so a stale OS equation is not shadowed
 * by a new private record. */
int evo_os_equation_write(const char *name, const unsigned char *data, unsigned length) {
    if (!name || name[0] != '^' || (unsigned char)name[1] < 0x10u ||
        (unsigned char)name[1] > 0x18u || name[2])
        return 0;
    if (!data || length < 3u || length > MAX_WORDS + 1u ||
        ((unsigned)data[0] | ((unsigned)data[1] << 8)) != length - 2u)
        goto fail;
    uint16_t translated[MAX_WORDS];
    uint8_t scopes[MAX_WORDS];
    unsigned depth = 0;
    unsigned count = 0;
    for (unsigned i = 2u; i < length; ++i) {
        /* FlowCE's tokenizer emits the extended pair ef 2e for '/'. The
         * native Y= editor emits one e42b token for the same expression. */
        if (data[i] == 0xefu) {
            if (i + 1u >= length || data[i + 1u] != 0x2eu ||
                count + 1u >= MAX_WORDS) goto fail;
            translated[count++] = 0xe42bu;
            ++i;
            continue;
        }
        /* FlowCE emits one square opcode; the observed Evo Y= editor stores
         * that as exponent followed by the digit 2. */
        if (data[i] == 0x0du) {
            if (count + 2u >= MAX_WORDS) goto fail;
            translated[count++] = 0xe42cu;
            translated[count++] = 0xe403u;
            continue;
        }
        /* The CE exp( token includes its opener; Evo stores e^( as a
         * two-token template. The closing parenthesis stays in the input. */
        if (data[i] == 0xbfu) {
            if (count + 2u >= MAX_WORDS || depth) goto fail;
            /* Exponential templates inside other parentheses are unmeasured. */
            translated[count++] = 0xe43cu;
            translated[count++] = 0xe410u;
            scopes[depth++] = 1u;
            continue;
        }
        if (data[i] == 0x11u) {
            if (!depth || count + (scopes[depth - 1u] ? 2u : 1u) >= MAX_WORDS)
                goto fail;
            translated[count++] = 0xe411u;
            if (scopes[--depth]) translated[count++] = 0xe411u;
            continue;
        }
        if (count + 1u >= MAX_WORDS) goto fail;
        translated[count] = os_token(data[i]);
        if (!translated[count]) goto fail;
        if (data[i] == 0x10u || data[i] == 0xc2u || data[i] == 0xc3u ||
            data[i] == 0xc4u || data[i] == 0xc5u || data[i] == 0xc6u ||
            data[i] == 0xc7u || data[i] == 0xbeu || data[i] == 0xbcu) {
            if (depth == MAX_WORDS) goto fail;
            for (unsigned j = 0; j < depth; ++j)
                if (scopes[j]) goto fail;
            scopes[depth++] = 0u;
        }
        ++count;
    }
    if (depth) goto fail;
    translated[count++] = 0;
    uint16_t os_name[2] = {
        (uint16_t)(0xe840u + (unsigned char)name[1] - 0x10u), 0
    };
    typedef void *(*lookup_fn)(const uint16_t *, unsigned);
    lookup_fn lookup = (lookup_fn)(uintptr_t)0x004578e1u;
    uint8_t **handle = (uint8_t **)lookup(os_name, 9u);
    if (!in_ram((uintptr_t)handle, 4u) ||
        !in_ram((uintptr_t)handle - 16u, 4u)) return 0;
    uint8_t *object = *handle;
    if (!in_ram((uintptr_t)object, 0x2cu) ||
        word(object + 0x18) != os_name[0]) {
        goto fail;
    }
    /* The handle table is not laid out identically for every Y slot:
     * observed Y1's vector handle is one entry before its object handle,
     * while Y2 and Y9 use two. Find the adjacent vector handle by its
     * checked target rather than a fixed table offset. */
    uint8_t *vector_handle = 0;
    for (unsigned delta = 4u; delta <= 16u; delta += 4u) {
        uint8_t *candidate = (uint8_t *)handle - delta;
        if (word(candidate) == (uintptr_t)object + 0x24u) {
            if (vector_handle) goto fail;
            vector_handle = candidate;
        }
    }
    if (!vector_handle) goto fail;
    typedef int (*resize_fn)(void *, unsigned);
    ((resize_fn)(uintptr_t)0x00452f49u)(vector_handle, count);
    handle = (uint8_t **)lookup(os_name, 9u);
    if (!in_ram((uintptr_t)handle, 4u)) goto fail;
    object = *handle;
    if (!in_ram((uintptr_t)object, 0x2cu + count * 2u) ||
        word(object + 0x18) != os_name[0] ||
        word(object + 0x28) != count) goto fail;
    for (unsigned i = 0; i < count; ++i) {
        object[0x2cu + 2u * i] = (uint8_t)translated[i];
        object[0x2du + 2u * i] = (uint8_t)(translated[i] >> 8);
    }
    /* The Y= editor sets bits 1 and 2 when a newly entered equation becomes
     * active. Without them, Y1 appears in Y= and USB but Graph omits it. */
    object[4] |= 6u;
    ++evo_os_equation_write_hits;
    return 1;
fail:
    ++evo_os_equation_write_failures;
    return -1;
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
    uint8_t scopes[MAX_WORDS];
    unsigned depth = 0;
    for (unsigned i = 0; i + 1u < words; ++i) {
        uint16_t token = half(tokens + i * 2u);
        if (token == 0xe43cu) {
            if (i + 2u >= words || half(tokens + (i + 1u) * 2u) != 0xe410u ||
                depth) {
                ++evo_os_equation_unsupported_tokens;
                return 0;
            }
            ce_equation[output++] = 0xbfu;
            scopes[depth++] = 1u;
            ++i;
            continue;
        }
        if (token == 0xe43du) {
            for (unsigned j = 0; j < depth; ++j)
                if (scopes[j]) {
                    ++evo_os_equation_unsupported_tokens;
                    return 0;
                }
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
        if (token == 0xe411u) {
            if (!depth) {
                ++evo_os_equation_unsupported_tokens;
                return 0;
            }
            if (scopes[--depth]) {
                if (i + 2u >= words || half(tokens + (i + 1u) * 2u) != 0xe411u) {
                    ++evo_os_equation_unsupported_tokens;
                    return 0;
                }
                ++i;
            }
        } else if (token == 0xe410u || token == 0xe43fu || token == 0xe440u ||
                   token == 0xe441u || token == 0xe442u || token == 0xe443u ||
                   token == 0xe444u || token == 0xe43bu || token == 0xe439u) {
            if (depth == MAX_WORDS) {
                ++evo_os_equation_unsupported_tokens;
                return 0;
            }
            for (unsigned j = 0; j < depth; ++j)
                if (scopes[j]) {
                    ++evo_os_equation_unsupported_tokens;
                    return 0;
                }
            scopes[depth++] = 0u;
        }
        ce_equation[output++] = (unsigned char)translated;
    }
    if (depth) {
        ++evo_os_equation_unsupported_tokens;
        return 0;
    }
    /* An empty OS slot is not an equation; allow the private EQY* fallback. */
    if (!output) return 0;
    if (data) *data = ce_equation;
    if (length) *length = (int)output;
    ++evo_os_equation_read_hits;
    return 1;
}
