#include "evo_program.h"
#include "evo_archive_write.h"

static const uint8_t first[] = "#EVOP SAVE 1\r\n  ";
static const uint8_t second[] = "#EVOP SAVE 2\r\n  ";
static const uint8_t wrong[] = "#EVOP SAVE X\r\n  ";

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0]) {
        int32_t result = EVO_ARCHIVE_ALREADY_PRESENT;
        if (evo_archive_info("EVSAVB", 0) < 0) {
            result = evo_archive_append_python_experimental(
                "EVSAVA", first, sizeof(first) - 1u);
            if (result >= 0)
                result = evo_archive_append_python_experimental(
                    "EVSAVB", second, sizeof(second) - 1u);
        }
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      result >= 0 ? 0x07ffu : 0xf800u);
    } else if (evo_key_token(event) == 0xe004u) {
        int32_t old_present = evo_archive_info("EVSAVA", 0) >= 0;
        int32_t conflict = evo_archive_replace_python_experimental(
            "EVSAVA", wrong, sizeof(wrong) - 1u,
            "EVSAVB", second, sizeof(second) - 1u);
        int32_t result = evo_archive_replace_python_experimental(
            "EVSAVA", first, sizeof(first) - 1u,
            "EVSAVB", second, sizeof(second) - 1u);
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      conflict == (old_present ? EVO_ARCHIVE_CONFLICT
                                               : EVO_ARCHIVE_ALREADY_PRESENT) && result >= 0
                        ? 0x07e0u : 0xf800u);
    } else if (evo_key_token(event) == 0xe0c8u) {
        return EVO_PROGRAM_EXIT;
    }
    return EVO_PROGRAM_CONTINUE;
}
