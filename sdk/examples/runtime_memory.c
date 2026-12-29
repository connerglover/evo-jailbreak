#include "evo_program.h"
#include <string.h>

static const unsigned char expected[8] = {1, 2, 3, 4, 5, 6, 7, 8};
static unsigned char buffer[12];
static volatile uint32_t copy_length = 8;

static int runtime_ok(void) {
    if (memset(buffer, 0xa5, sizeof(buffer)) != buffer ||
            memcpy(buffer, expected, copy_length) != buffer ||
            memcmp(buffer, expected, copy_length) != 0 ||
            memcmp(buffer + 8, expected, 1) <= 0 ||
            memcmp(expected, buffer + 8, 1) >= 0)
        return 0;
    if (memmove(buffer + 2, buffer, copy_length) != buffer + 2 ||
            memcmp(buffer + 2, expected, copy_length) != 0 ||
            buffer[0] != 1 || buffer[1] != 2)
        return 0;
    if (memmove(buffer, buffer + 2, copy_length) != buffer ||
            memcmp(buffer, expected, copy_length) != 0 ||
            strlen("EVOP") != 4 || strlen("") != 0)
        return 0;
    return 1;
}

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0])
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      runtime_ok() ? 0x07e0u : 0xf800u);
    if (evo_key_token(event) == 0xe0c8u) return EVO_PROGRAM_EXIT;
    return EVO_PROGRAM_CONTINUE;
}
