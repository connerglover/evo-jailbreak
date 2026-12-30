"""Emulator control for 1..8 element stock-format RAM integer lists."""

from __future__ import annotations

import probe_evop_ram_temp_create as trial


trial.OUTPUT_PREFIX = "evop-ram-create-general-"
trial.SCOPE = "disposable v5 emulator; bounded 1..8 integer RAM list creation"
trial.NEGATIVE_RGB = (255, 255, 0)
trial.EXPECTED_FILE = trial.ROOT / ".build/ram-list-layout-xxpus_1a/EVLST.8xl2"
trial.EXPECTED_SHA256 = "41498e303036d36f657c82b15f9a924d791d7da9b212636f93f93746702ccf8d"
trial.MORE_EXPECTED = {
    "EVONE": (trial.ROOT / ".build/ram-list-layout-y72zyvxb/EVLST.8xl2",
              "e0f99da331e1f28f324c3411af6ad27066d119df3cebf70f9506e0a734fefa0b"),
    "EVTWO": (trial.ROOT / ".build/ram-list-layout-bufsypms/EVLST.8xl2",
              "7ecb6147e18eb677fa072dedc6e31167ef5adb192fc84856157b925435818c0b"),
    "EVEIG": (trial.ROOT / ".build/ram-list-layout-hk4w89or/EVLST.8xl2",
              "919858b16406f78b527a65e6e3752eae78b2b4eebca50ea9594f16151ffd54ee"),
    "EVMAX": (trial.ROOT / ".build/ram-list-layout-v571jbxe/EVLST.8xl2",
              "afcb506cc27a0838acf8f6f45f0947b32e4c733d5e3f6b1b038fb4e023f743d1"),
}
trial.PROBE = r'''
#include "evo_program.h"

static const uint16_t mixed[4] = {0u, 99u, 100u, 255u};
static const uint16_t one[1] = {7u};
static const uint16_t two[2] = {7u, 8u};
static const uint16_t eight[8] = {1u, 2u, 3u, 4u, 5u, 6u, 7u, 8u};
static const uint16_t maximum[1] = {999u};
static const uint16_t bad[1] = {1000u};

static __attribute__((noinline)) int32_t create(const char *name,
                                                 const uint16_t *values,
                                                 uint32_t length) {
    return evo_ram_create_small_int_list(name, values, length);
}

static int run_creation(void) {
    if (create(0, one, 1u) != EVO_PROGRAM_BAD_ARGUMENT ||
            create("EVS", one, 1u) != EVO_PROGRAM_BAD_ARGUMENT ||
            create("EVSAV!", one, 1u) != EVO_PROGRAM_BAD_ARGUMENT ||
            create("EVSAV", one, 0u) != EVO_PROGRAM_BAD_ARGUMENT ||
            create("EVSAV", one, 9u) != EVO_PROGRAM_BAD_ARGUMENT ||
            create("EVSAV", bad, 1u) != EVO_PROGRAM_BAD_ARGUMENT)
        return 5;
    const char *names[5] = {"EVSAV", "EVONE", "EVTWO", "EVEIG", "EVMAX"};
    const uint16_t *sources[5] = {mixed, one, two, eight, maximum};
    const uint32_t lengths[5] = {4u, 1u, 2u, 8u, 1u};
    unsigned created_any = 0;
    for (unsigned at = 0; at < 5u; ++at) {
        int32_t result = create(names[at], sources[at], lengths[at]);
        if (result == (int32_t)lengths[at]) created_any = 1u;
        else if (result != 0) return result == EVO_PROGRAM_UNAVAILABLE ? 4 : 3;
    }
    return created_any ? 1 : 2;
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
                      result == 4 ? 0xffe0u :
                      result == 5 ? 0x07ffu : 0xf800u);
    }
    if (evo_key_token(event) == 0xe0c8u) return EVO_PROGRAM_EXIT;
    return EVO_PROGRAM_CONTINUE;
}
'''


if __name__ == "__main__":
    trial.main()
