#include <stdint.h>

/* Generated constants identify one exact guest-delivered Archive image. */
#define IMAGE_BYTES __IMAGE_BYTES__u
#define IMAGE_HASH __IMAGE_HASH__u
#define SIG0 __SIG0__u
#define SIG1 __SIG1__u
#define SIG2 __SIG2__u
#define SIG3 __SIG3__u

#define SLOT ((volatile uint32_t *)0x200a75e0u)
#define RECORD ((volatile uint32_t *)0x2009c7a0u)
#define META ((volatile uint32_t *)0x2009c780u)
#define ORIGINAL 0x00674390u

int evo_entry(void) {
    if (*SLOT == (uint32_t)RECORD) {
        if (*(volatile uint32_t *)0x2009c798u != 79u) return 1;
        *SLOT = ORIGINAL;
        for (unsigned i = 0; i < 16u; ++i) META[i] = 0;
        return 195; /* Python integer 97 */
    }
    if (*SLOT != ORIGINAL) return 1;
    /* After native Quit, SmartPad is original but the old record remains. */
    if (*(volatile uint32_t *)0x2009c7bcu == 0x52535452u) {
        for (unsigned i = 0; i < 16u; ++i) META[i] = 0;
    }
    for (unsigned i = 0; i < 16u; ++i) if (META[i]) return 1;

    uint32_t found = 0;
    for (uint32_t at = 0x00680000u; at <= 0x01000000u - IMAGE_BYTES; at += 4u) {
        const volatile uint32_t *signature = (const volatile uint32_t *)at;
        if (signature[0] != SIG0 || signature[1] != SIG1 ||
            signature[2] != SIG2 || signature[3] != SIG3) continue;
        const volatile uint8_t *candidate = (const volatile uint8_t *)at;
        uint32_t hash = 2166136261u;
        for (uint32_t i = 0; i < IMAGE_BYTES; ++i)
            hash = (hash ^ candidate[i]) * 16777619u;
        if (hash != IMAGE_HASH) continue;
        if (found) return 1; /* Ambiguous Archive image. */
        found = at;
    }
    if (!found) return 1;
    RECORD[0] = 0xb8u;
    RECORD[1] = 0x005c64bau;
    RECORD[2] = 0x006743d1u;
    RECORD[3] = found | 1u;
    RECORD[4] = 0x00674485u;
    *SLOT = (uint32_t)RECORD;
    return 85; /* Python integer 42 */
}
