/* Shows green when the runner's timer callback is live. */
#include "evo_program.h"

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0]) {
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      evo_ticks(api) ? 0x07e0u : 0xf800u);
        return EVO_PROGRAM_CONTINUE;
    }
    return evo_key_token(event) == 0xe0c8u ? EVO_PROGRAM_EXIT
                                            : EVO_PROGRAM_CONTINUE;
}
