/* Read-only Archive example for the synthetic APPIMG fixture. */
#include "evo_program.h"

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0]) {
        uint8_t raw[1536];
        char name[9];
        name[0] = 'A'; name[1] = 'P'; name[2] = 'P';
        name[3] = 'I'; name[4] = 'M'; name[5] = 'G';
        name[6] = 0;
        int32_t size = evo_archive_read_raw(name, raw, sizeof(raw));
        /* Green means the archived record was found and copied in full. */
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      size == 1536 ? 0x07e0u : 0xf800u);
        return EVO_PROGRAM_CONTINUE;
    }
    return evo_key_token(event) == 0xe0c8u ? EVO_PROGRAM_EXIT
                                            : EVO_PROGRAM_CONTINUE;
}
