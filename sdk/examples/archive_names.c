/* Read two archived Python variables whose names contain a digit and '_'. */
#include "evo_program.h"

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0]) {
        uint8_t digit[64], underscore[64];
        int32_t first = evo_archive_read_raw("TEST1", digit, sizeof(digit));
        int32_t second = evo_archive_read_raw("TEST_2", underscore,
                                              sizeof(underscore));
        int good = first == 40 && second == 41 &&
                   digit[8] == 0x13 && digit[9] == 0x01 &&
                   digit[16] == 5 && digit[24] == '1' &&
                   underscore[8] == 0x13 && underscore[9] == 0x01 &&
                   underscore[16] == 6 && underscore[24] == '_' &&
                   underscore[25] == '2' &&
                   evo_archive_read_raw("1TEST", digit, sizeof(digit)) ==
                       EVO_PROGRAM_BAD_ARGUMENT &&
                   evo_archive_read_raw("TEST1", digit, 4) ==
                       EVO_PROGRAM_BAD_ARGUMENT;
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      good ? 0x07e0u : 0xf800u);
    }
    return evo_key_token(event) == 0xe0c8u ? EVO_PROGRAM_EXIT
                                            : EVO_PROGRAM_CONTINUE;
}
