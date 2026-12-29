#include "evo_program.h"
#include "palette.h"

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0]) {
        palette_reset();
        evo_fill_rect(api, 0, 0, api->width, api->height, 0x0014u);
        evo_fill_rect(api, 120, 40, 80, 160, palette_next());
    } else if (evo_key_token(event) == 0xe004u) {
        evo_fill_rect(api, 120, 40, 80, 160, palette_next());
    } else if (evo_key_token(event) == 0xe0c8u) {
        return EVO_PROGRAM_EXIT;
    }
    return EVO_PROGRAM_CONTINUE;
}
