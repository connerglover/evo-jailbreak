/* Linked read-only text rendered without an OS font or mutable globals. */
#include "evo_program.h"

static const char title[] = "EVOP SDK 1";
static const char detail[] = "TEXT 123\nREADY!";

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0]) {
        evo_fill_rect(api, 0, 0, api->width, api->height, 0x0014u);
        evo_draw_text_n(api, 20, 30, title, sizeof(title) - 1,
                        2, 0xffffu, 0x0014u, 1);
        evo_draw_text_n(api, 20, 60, detail, sizeof(detail) - 1,
                        2, 0x07e0u, 0x0014u, 0);
        evo_draw_text_n(api, 316, 238, "X", 1,
                        2, 0xf800u, 0x0014u, 0);
    }
    return evo_key_token(event) == 0xe0c8u ? EVO_PROGRAM_EXIT
                                            : EVO_PROGRAM_CONTINUE;
}
