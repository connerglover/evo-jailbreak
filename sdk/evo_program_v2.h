#ifndef EVO_PROGRAM_V2_H
#define EVO_PROGRAM_V2_H

#include "evo_program.h"

/* Experimental EVOP ABI 2. The v1 table is an exact prefix, including its
 * null write_var callback. A v1 carrier can keep using its original API.
 * Only a runner advertising this size, version, and capability may accept the
 * typed write below. This is not part of the current v7 hardware package.
 */
#define EVO_PROGRAM_ABI_V2 2u
#define EVO_V2_CAP_LIST_REPLACE1 1u
#define EVO_V2_CAP_APPVAR_BYTE200 2u
#define EVO_V2_CAP_APPVAR_OFFSET 4u
#define EVO_V2_OP_REPLACE_EXPECTED 1u
#define EVO_V2_OP_APPVAR_BYTE200 2u
#define EVO_V2_OP_APPVAR_OFFSET 3u

typedef struct evo_program_api_v2 {
    evo_program_api_v1 v1;
    uint32_t version;
    uint32_t capabilities;
    int32_t (*write_typed)(const char *name, uint32_t type_id,
                           const void *data, uint32_t size, uint32_t operation);
} evo_program_api_v2;

/* Operation 1 takes two native-endian uint16_t list values: expected and
 * replacement. Operation 2 takes two AppVar bytes: expected and replacement.
 * Operation 3 takes a body-relative AppVar offset (little-endian uint16_t),
 * expected byte, and replacement byte. Each operation requires its own
 * capability before the callback is called.
 * A runner still validates type, shape, name, and storage for the operation.
 */
EVO_INLINE int32_t evo_write_typed_v2(const evo_program_api_v1 *api,
                                      const char *name, uint32_t type_id,
                                      const void *data, uint32_t size,
                                      uint32_t operation) {
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v2))
        return EVO_PROGRAM_UNAVAILABLE;
    const evo_program_api_v2 *v2 = (const evo_program_api_v2 *)api;
    if (v2->version != EVO_PROGRAM_ABI_V2 || !v2->write_typed)
        return EVO_PROGRAM_UNAVAILABLE;
    uint32_t required_capability;
    if (operation == EVO_V2_OP_REPLACE_EXPECTED)
        required_capability = EVO_V2_CAP_LIST_REPLACE1;
    else if (operation == EVO_V2_OP_APPVAR_BYTE200)
        required_capability = EVO_V2_CAP_APPVAR_BYTE200;
    else if (operation == EVO_V2_OP_APPVAR_OFFSET)
        required_capability = EVO_V2_CAP_APPVAR_OFFSET;
    else
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (!(v2->capabilities & required_capability))
        return EVO_PROGRAM_UNAVAILABLE;
    return v2->write_typed(name, type_id, data, size, operation);
}

#endif
