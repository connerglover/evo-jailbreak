/* A linked, read-only sprite with a transparent border. */
#include "evo_program.h"

static const uint16_t sprite[16] = {
    0xffff, 0xf81f, 0xf81f, 0xffff,
    0xf81f, 0x07e0, 0x07e0, 0xf81f,
    0xf81f, 0x07e0, 0x07e0, 0xf81f,
    0xffff, 0xf81f, 0xf81f, 0xffff,
};

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0]) {
        evo_fill_rect(api, 0, 0, api->width, api->height, 0x0014u);
        evo_blit_rgb565(api, 30, 40, sprite, 4, 4, 0xffffu, 1);
    }
    return evo_key_token(event) == 0xe0c8u ? EVO_PROGRAM_EXIT
                                            : EVO_PROGRAM_CONTINUE;
}
