/* Freestanding memory and string primitives for linked EVOP programs.
 * Weak definitions let a project supply its own implementation.
 */
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#define EVO_WEAK __attribute__((weak))

EVO_WEAK void *memcpy(void *destination, const void *source, size_t count) {
    unsigned char *out = destination;
    const unsigned char *in = source;
    for (size_t at = 0; at < count; ++at) out[at] = in[at];
    return destination;
}

EVO_WEAK void *memmove(void *destination, const void *source, size_t count) {
    unsigned char *out = destination;
    const unsigned char *in = source;
    if (out == in || count == 0) return destination;
    if ((uintptr_t)out < (uintptr_t)in) {
        for (size_t at = 0; at < count; ++at) out[at] = in[at];
    } else {
        while (count) {
            --count;
            out[count] = in[count];
        }
    }
    return destination;
}

EVO_WEAK void *memset(void *destination, int value, size_t count) {
    unsigned char *out = destination;
    for (size_t at = 0; at < count; ++at) out[at] = (unsigned char)value;
    return destination;
}

EVO_WEAK int memcmp(const void *left, const void *right, size_t count) {
    const unsigned char *a = left;
    const unsigned char *b = right;
    for (size_t at = 0; at < count; ++at)
        if (a[at] != b[at]) return a[at] < b[at] ? -1 : 1;
    return 0;
}

EVO_WEAK size_t strlen(const char *text) {
    size_t length = 0;
    while (text[length]) ++length;
    return length;
}
