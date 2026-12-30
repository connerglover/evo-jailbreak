#include "evo_program.h"

static int32_t unavailable(const evo_program_api_v1 *api) {
    uint8_t byte = 0xa5u;
    if (evo_read_var(0, "TEST", &byte, 1u) != EVO_PROGRAM_UNAVAILABLE ||
            evo_write_var(0, "TEST", &byte, 1u) != EVO_PROGRAM_UNAVAILABLE ||
            evo_read_var(api, "TEST", &byte, 1u) != EVO_PROGRAM_UNAVAILABLE ||
            evo_write_var(api, "TEST", &byte, 1u) != EVO_PROGRAM_UNAVAILABLE)
        return 0;
    evo_program_api_v1 altered = *api;
    altered.read_var = (int32_t (*)(const char *, void *, uint32_t))(uintptr_t)1u;
    altered.write_var = (int32_t (*)(const char *, const void *, uint32_t))(uintptr_t)1u;
    altered.magic = 0u;
    if (evo_read_var(&altered, "TEST", &byte, 1u) != EVO_PROGRAM_UNAVAILABLE ||
            evo_write_var(&altered, "TEST", &byte, 1u) != EVO_PROGRAM_UNAVAILABLE)
        return 0;
    altered.magic = EVO_PROGRAM_API_MAGIC;
    altered.size = offsetof(evo_program_api_v1, read_var) +
                   sizeof(altered.read_var) - 1u;
    if (evo_read_var(&altered, "TEST", &byte, 1u) != EVO_PROGRAM_UNAVAILABLE)
        return 0;
    altered.size = offsetof(evo_program_api_v1, write_var) +
                   sizeof(altered.write_var) - 1u;
    if (evo_write_var(&altered, "TEST", &byte, 1u) != EVO_PROGRAM_UNAVAILABLE)
        return 0;
    return byte == 0xa5u;
}

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0])
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      unavailable(api) ? 0x07e0u : 0xf800u);
    if (evo_key_token(event) == 0xe0c8u) return EVO_PROGRAM_EXIT;
    return EVO_PROGRAM_CONTINUE;
}
