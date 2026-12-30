#include "evo_program.h"
#include "evo_save.h"
#include "evo_save_blob.h"

static uint8_t value[EVO_SAVE_BLOB_MAX_BYTES + 1u];

static void pattern(uint8_t mask, uint32_t length) {
    for (uint32_t at = 0; at < length; ++at)
        value[at] = (uint8_t)at ^ mask;
}

static uint16_t state_color(void) {
    int32_t length = evo_save_blob_read("BLB", 0, 0);
    if (length == EVO_SAVE_CONFLICT) {
        value[0] = 0x77u;
        return evo_save_blob_read("BLB", value, sizeof(value)) ==
                   EVO_SAVE_CONFLICT && value[0] == 0x77u ? 0xf800u : 0xf81fu;
    }
    if (length != 1020 && length != 513 && length != 256 && length != 0)
        return 0xf800u;
    value[0] = 0x77u;
    int32_t short_size = evo_save_blob_read(
        "BLB", value, length ? (uint32_t)length - 1u : 0u);
    if (short_size != (length ? EVO_SAVE_INVALID : 0) ||
            value[0] != 0x77u ||
            evo_save_blob_read("BLB", value, sizeof(value)) != length)
        return 0xf800u;
    uint32_t first = length == 1020, second = first;
    uint32_t short_value = length == 513, boundary = length == 256;
    for (uint32_t at = 0; at < (uint32_t)length; ++at) {
        first &= value[at] == ((uint8_t)at ^ 0x5au);
        second &= value[at] == ((uint8_t)at ^ 0xa5u);
        short_value &= value[at] == ((uint8_t)at ^ 0x3cu);
        boundary &= value[at] == ((uint8_t)at ^ 0x22u);
    }
    return first ? 0x07e0u : second ? 0x07ffu :
           short_value ? 0xffe0u : boundary ? 0xf81fu :
           length == 0 ? 0x001fu : 0xf800u;
}

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1) || !event)
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event[0]) {
        if (evo_save_blob_write("BLB", value,
                                EVO_SAVE_BLOB_MAX_BYTES + 1u) != EVO_SAVE_INVALID)
            return EVO_PROGRAM_BAD_ARGUMENT;
        if (evo_save_blob_read("BLB", 0, 0) == EVO_SAVE_NOT_FOUND) {
            pattern(0x5au, EVO_SAVE_BLOB_MAX_BYTES);
            if (evo_save_blob_write("BLB", value,
                                    EVO_SAVE_BLOB_MAX_BYTES) < 0)
                return EVO_PROGRAM_BAD_ARGUMENT;
        }
    } else if (evo_key_token(event) == 0xe004u) {
        if (evo_save_blob_read("BLB", 0, 0) == 513) {
            if (evo_save_blob_write("BLB", 0, 0) < 0)
                return EVO_PROGRAM_BAD_ARGUMENT;
        } else if (evo_save_blob_read("BLB", 0, 0) == 0) {
            pattern(0x22u, 256u);
            if (evo_save_blob_write("BLB", value, 256u) < 0)
                return EVO_PROGRAM_BAD_ARGUMENT;
        } else {
            pattern(0xa5u, EVO_SAVE_BLOB_MAX_BYTES);
            if (evo_save_blob_write("BLB", value,
                                    EVO_SAVE_BLOB_MAX_BYTES) < 0)
                return EVO_PROGRAM_BAD_ARGUMENT;
        }
    } else if (evo_key_token(event) == 0xe005u) {
        pattern(0x3cu, 513u);
        if (evo_save_blob_write("BLB", value, 513u) < 0)
            return EVO_PROGRAM_BAD_ARGUMENT;
    } else if (evo_key_token(event) == 0xe0c8u) {
        return EVO_PROGRAM_EXIT;
    }
    evo_fill_rect(api, 0, 0, api->width, api->height, state_color());
    return EVO_PROGRAM_CONTINUE;
}
