/* Emulator-only OS 7.1.0.4421 restore of a named archived Python variable.
 * The variable-manager layout and call have not been validated on hardware.
 */
#include <stdint.h>

#define TAG(n) (((n) << 1) | 1u)
#define ARCHIVE_TOP 0x00ffffd4u
#define ARCHIVE_FLOOR 0x00680000u
#ifndef EVO_EXPECT_OS_WORD
#define EVO_EXPECT_OS_WORD 0xf0002500u
#endif
#ifndef EVO_NAME_WORD0
#define EVO_NAME_WORD0 0xe815e804u  /* EV */
#endif
#ifndef EVO_NAME_WORD1
#define EVO_NAME_WORD1 0xe80ee80cu  /* MO */
#endif
#ifndef EVO_NAME_WORD2
#define EVO_NAME_WORD2 0x0000e803u  /* D */
#endif
#ifndef EVO_RECORD_LENGTH
#define EVO_RECORD_LENGTH 43u
#endif

uint32_t evo_entry(void *self, uint32_t nargs, uint32_t nkw) {
    (void)self;
    (void)nargs;
    (void)nkw;
    if (*(volatile uint32_t *)0x00382504u != EVO_EXPECT_OS_WORD ||
            *(volatile uint32_t *)0x00384a5cu != 0xb08db5f0u)
        return TAG(44);

    uint32_t cursor = ARCHIVE_TOP, archive_header = 0u;
    for (uint32_t at = 0u; at < 64u; ++at) {
        volatile uint32_t *header = (volatile uint32_t *)(uintptr_t)cursor;
        if (header[0] == 0xffffffffu) break;
        uint32_t length = header[4];
        uint32_t padded = (length + 3u) & ~3u;
        if (header[0] != 0x23455432u || length == 0u ||
                cursor < ARCHIVE_FLOOR + 44u ||
                padded > cursor - ARCHIVE_FLOOR - 44u)
            return TAG(45);
        if (header[7] == EVO_NAME_WORD0 &&
                header[8] == EVO_NAME_WORD1 &&
                header[9] == EVO_NAME_WORD2 && header[10] == 0u) {
            if (archive_header || header[3] != 17u ||
                    length != EVO_RECORD_LENGTH ||
                    *(volatile uint8_t *)(uintptr_t)(cursor + 4u) != 255u)
                return TAG(45);
            archive_header = cursor;
        }
        cursor -= padded + 44u;
    }
    if (!archive_header) return TAG(45);

    uint32_t meta_address = 0u;
    for (uint32_t at = 0x200f0000u; at < 0x2017ffdc; at += 4u) {
        volatile uint32_t *meta = (volatile uint32_t *)(uintptr_t)at;
        if (meta[0] == 0x1111u && meta[1] == 1u &&
                meta[6] == EVO_NAME_WORD0 &&
                meta[7] == EVO_NAME_WORD1 &&
                meta[8] == EVO_NAME_WORD2 && meta[9] == 0u) {
            if (meta_address) return TAG(46);
            meta_address = at;
        }
    }
    if (!meta_address) return TAG(47);

    uint32_t object_address = 0u;
    for (uint32_t at = 0x20100000u; at < 0x2017ffd0u; at += 4u) {
        volatile uint32_t *object = (volatile uint32_t *)(uintptr_t)at;
        if (object[0] == meta_address &&
                object[1] >= 0x200f0000u && object[1] < 0x20180000u) {
            if (object_address) return TAG(48);
            object_address = at;
        }
    }
    if (!object_address) return TAG(49);

    ((uint32_t (*)(void *, uint32_t))0x0044ddf9u)(
        (void *)(uintptr_t)object_address, 0u);
    return *(volatile uint8_t *)(uintptr_t)(archive_header + 4u) == 0u ?
        TAG(42) : TAG(50);
}
