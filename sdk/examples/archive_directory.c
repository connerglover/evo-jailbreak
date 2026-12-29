/* Discover active Archive variables without assuming fixed record addresses. */
#include "evo_program.h"

static int same(const char *left, const char *right) {
    while (*left && *right && *left == *right) {
        ++left;
        ++right;
    }
    return *left == *right;
}

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0]) {
        evo_archive_record record;
        uint32_t appimg = 0, multiapp = 0, gcfixc = 0, gcfixd = 0;
        int valid = evo_archive_record_at(0, 0) == EVO_PROGRAM_BAD_ARGUMENT &&
                    evo_archive_record_at(2048, &record) == EVO_PROGRAM_BAD_ARGUMENT;
        for (uint32_t at = 0; at < 64u; ++at) {
            int32_t result = evo_archive_record_at(at, &record);
            if (result == EVO_PROGRAM_UNAVAILABLE) break;
            if (result != 1 || !record.raw_size ||
                    evo_archive_info(record.name, 0) != (int32_t)record.raw_size) {
                valid = 0;
                break;
            }
            if (same(record.name, "APPIMG"))
                appimg = record.type_id == 17u && record.raw_size == 1536u;
            if (same(record.name, "MULTIAPP"))
                multiapp = record.type_id == 17u;
            if (same(record.name, "GCFIXC")) gcfixc = 1;
            if (same(record.name, "GCFIXD")) gcfixd = 1;
        }
        valid &= appimg && multiapp && gcfixc && !gcfixd;
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      valid ? 0x07e0u : 0xf800u);
    }
    return evo_key_token(event) == 0xe0c8u ? EVO_PROGRAM_EXIT
                                            : EVO_PROGRAM_CONTINUE;
}
