#include "evo_program.h"
#include "evo_archive_write.h"

static const uint8_t first[] = "#EVOP SAVE 1\r\n  ";
static const uint8_t second[] = "#EVOP SAVE 2\r\n  ";
static const uint8_t malformed[] = "#EVOP SAVE 3\n   ";

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0]) {
        int32_t a = evo_archive_append_python_experimental(
            "EVSAVA", first, sizeof(first) - 1u);
        int32_t b = evo_archive_append_python_experimental(
            "EVSAVB", second, sizeof(second) - 1u);
        int32_t conflict = evo_archive_append_python_experimental(
            "EVSAVA", second, sizeof(second) - 1u);
        int32_t invalid = evo_archive_append_python_experimental(
            "evsava", first, sizeof(first) - 1u);
        int32_t bad_line_ending = evo_archive_append_python_experimental(
            "EVSAVC", malformed, sizeof(malformed) - 1u);
        uint16_t color = (a >= 0 && b >= 0 &&
                          conflict == EVO_ARCHIVE_CONFLICT &&
                          invalid == EVO_ARCHIVE_INVALID &&
                          bad_line_ending == EVO_ARCHIVE_INVALID) ? 0x07e0u : 0xf800u;
        evo_fill_rect(api, 0, 0, api->width, api->height, color);
    }
    if (evo_key_token(event) == 0xe0c8u) return EVO_PROGRAM_EXIT;
    return EVO_PROGRAM_CONTINUE;
}
