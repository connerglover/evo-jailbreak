"""Validate the opt-in bounded SDK RAM list creator in a disposable emulator."""

from __future__ import annotations

import probe_evop_ram_temp_create as trial


trial.OUTPUT_PREFIX = "evop-ram-create-sdk-"
trial.SCOPE = "disposable v5 emulator; opt-in SDK three-number RAM list creation"
trial.NEGATIVE_RGB = (255, 255, 0)
trial.OTHER_NAME = "EVNEW"
trial.OTHER_EXPECTED_FILE = trial.ROOT / ".build/ram-list-layout-rtuyusd7/EVLST.8xl2"
trial.OTHER_EXPECTED_SHA256 = "a556932b3e50d9203af39cc9c7f49eb7b27724ee2461c1e3cc765779c6ef7d29"
trial.PROBE = r'''
#include "evo_program.h"

static const uint16_t values[3] = {44u, 55u, 66u};
static const uint16_t invalid[3] = {44u, 55u, 100u};
static const uint16_t other_values[3] = {1u, 2u, 3u};

static int run_creation(void) {
    if (evo_ram_create_list3_small(0, values) != EVO_PROGRAM_BAD_ARGUMENT ||
            evo_ram_create_list3_small("EVSA", values) != EVO_PROGRAM_BAD_ARGUMENT ||
            evo_ram_create_list3_small("EVSAV!", values) != EVO_PROGRAM_BAD_ARGUMENT ||
            evo_ram_create_list3_small("EVSAV", invalid) != EVO_PROGRAM_BAD_ARGUMENT)
        return 5;
    int32_t created = evo_ram_create_list3_small("EVSAV", values);
    if (created != 3 && created != 0)
        return created == EVO_PROGRAM_BAD_ARGUMENT ? 3 :
               created == EVO_PROGRAM_UNAVAILABLE ? 4 : 0;
    int32_t other = evo_ram_create_list3_small("EVNEW", other_values);
    if (other != 3 && other != 0)
        return other == EVO_PROGRAM_BAD_ARGUMENT ? 3 :
               other == EVO_PROGRAM_UNAVAILABLE ? 4 : 0;
    return created == 3 || other == 3 ? 1 : 2;
}

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0]) {
        int result = run_creation();
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      result == 1 ? 0x07e0u :
                      result == 2 ? 0x001fu :
                      result == 3 ? 0xf81fu :
                      result == 4 ? 0xffe0u :
                      result == 5 ? 0x07ffu : 0xf800u);
    }
    if (evo_key_token(event) == 0xe0c8u) return EVO_PROGRAM_EXIT;
    return EVO_PROGRAM_CONTINUE;
}
'''


if __name__ == "__main__":
    trial.main()
