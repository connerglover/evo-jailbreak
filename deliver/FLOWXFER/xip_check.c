#include <stdint.h>

/* Read-only flash scan. No SmartPad hook or FlowEVO image entry is called. */
#define IMAGE_BYTES 2025244u
#define IMAGE_HASH 0x8b239865u
#define SIG0 0x466cb57fu
#define SIG1 0xf8cdb082u
#define SIG2 0x4b259000u
#define SIG3 0x4a25681bu

int evo_entry(void) {
    uint32_t found = 0;
    for (uint32_t at = 0x00680000u; at <= 0x01000000u - IMAGE_BYTES; ++at) {
        const volatile uint8_t *candidate = (const volatile uint8_t *)at;
        uint32_t j = 0;
        for (; j < 16u; ++j) {
            uint32_t word = j < 4u ? SIG0 : j < 8u ? SIG1 :
                            j < 12u ? SIG2 : SIG3;
            if (candidate[j] != ((word >> ((j & 3u) * 8u)) & 255u)) break;
        }
        if (j != 16u) continue;
        uint32_t hash = 2166136261u;
        for (uint32_t i = 0; i < IMAGE_BYTES; ++i)
            hash = (hash ^ candidate[i]) * 16777619u;
        if (hash != IMAGE_HASH) continue;
        if (found) return 5; /* Tagged Python integer 2: duplicate image. */
        found = at;
    }
    return found ? 85 : 3; /* Tagged Python integers 42 and 1. */
}
