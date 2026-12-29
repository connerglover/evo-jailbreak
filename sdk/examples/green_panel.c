#include "evo_program.h"

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0]) {
        evo_fill_rect(api, 0, 0, api->width, api->height, 0x07e0u);
        evo_fill_rect(api, 80, 80, 160, 80, 0xffffu);
    }
    if (evo_key_token(event) == 0xe0c8u)
        return EVO_PROGRAM_EXIT;
    return EVO_PROGRAM_CONTINUE;
}
