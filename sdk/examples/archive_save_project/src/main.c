#include "evo_program.h"
#include "evo_save.h"

static const uint8_t one[] = {0x11u};
static const uint8_t two[] = {0x22u};
static const uint8_t three[] = {0x33u};

static uint16_t read_color(void) {
    uint8_t value = 0;
    int32_t size = evo_save_read("SAVETST", &value, sizeof(value));
    if (size != 1) return 0xf800u;
    uint8_t short_buffer = 0xa5u;
    if (evo_save_read("SAVETST", &short_buffer, 0u) != EVO_SAVE_INVALID ||
            short_buffer != 0xa5u ||
            evo_save_read("SAVETST", 0, 0u) != 1)
        return 0xf800u;
    return value == 0x11u ? 0x001fu :
           value == 0x22u ? 0x07e0u :
           value == 0x33u ? 0xffe0u : 0xf800u;
}

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0]) {
        if (evo_save_read("SAVETST", 0, 0u) == EVO_SAVE_NOT_FOUND &&
                evo_save_write("SAVETST", one, sizeof(one)) < 0)
            evo_fill_rect(api, 0, 0, api->width, api->height, 0xf800u);
        else
            evo_fill_rect(api, 0, 0, api->width, api->height, read_color());
    } else if (evo_key_token(event) == 0xe004u) {
        int32_t result = evo_save_write("SAVETST", two, sizeof(two));
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      result >= 0 ? read_color() : 0xf800u);
    } else if (evo_key_token(event) == 0xe005u) {
        int32_t result = evo_save_write("SAVETST", three, sizeof(three));
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      result >= 0 ? read_color() : 0xf800u);
    } else if (evo_key_token(event) == 0xe0c8u) {
        return EVO_PROGRAM_EXIT;
    }
    return EVO_PROGRAM_CONTINUE;
}
