/* Read a large archived Python variable through a small bounded buffer. */
#include "evo_program.h"

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0]) {
        uint32_t type = 0;
        uint8_t first[4] = {0}, last[4] = {0}, guard[4] = {7, 7, 7, 7};
        int good = evo_archive_info("APPIMG", &type) == 1536 && type == 17 &&
                   evo_archive_read_at("APPIMG", 0, first, sizeof(first)) == 4 &&
                   first[0] == 1 && first[1] == 0 &&
                   first[2] == 0 && first[3] == 0 &&
                   evo_archive_read_at("APPIMG", 1535, last, sizeof(last)) == 1 &&
                   last[0] == 0 && last[1] == 0 &&
                   evo_archive_read_at("APPIMG", 1536, last, sizeof(last)) == 0 &&
                   evo_archive_read_at("APPIMG", 0, 0, 1) ==
                       EVO_PROGRAM_BAD_ARGUMENT &&
                   evo_archive_read_raw("APPIMG", guard, sizeof(guard)) ==
                       EVO_PROGRAM_BAD_ARGUMENT &&
                   guard[0] == 7 && guard[3] == 7 &&
                   evo_archive_info("1APP", 0) == EVO_PROGRAM_BAD_ARGUMENT &&
                   evo_archive_info("MISSING", 0) == EVO_PROGRAM_UNAVAILABLE;
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      good ? 0x07e0u : 0xf800u);
    }
    return evo_key_token(event) == 0xe0c8u ? EVO_PROGRAM_EXIT
                                            : EVO_PROGRAM_CONTINUE;
}
