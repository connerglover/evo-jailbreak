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
#define EVO_V2_OP_REPLACE_EXPECTED 1u

typedef struct evo_program_api_v2 {
    evo_program_api_v1 v1;
    uint32_t version;
    uint32_t capabilities;
    int32_t (*write_typed)(const char *name, uint32_t type_id,
                           const void *data, uint32_t size, uint32_t operation);
} evo_program_api_v2;

/* The only v2 write prototype takes two native-endian uint16_t values:
 * expected, replacement. It updates one existing five-letter RAM list whose
 * sole integer preserves its zero/nonzero token shape. The helper returns 1
 * for a write, 0 if already updated, or a negative EVO_PROGRAM result.
 */
EVO_INLINE int32_t evo_write_typed_v2(const evo_program_api_v1 *api,
                                      const char *name, uint32_t type_id,
                                      const void *data, uint32_t size,
                                      uint32_t operation) {
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v2))
        return EVO_PROGRAM_UNAVAILABLE;
    const evo_program_api_v2 *v2 = (const evo_program_api_v2 *)api;
    if (v2->version != EVO_PROGRAM_ABI_V2 ||
            !(v2->capabilities & EVO_V2_CAP_LIST_REPLACE1) ||
            !v2->write_typed)
        return EVO_PROGRAM_UNAVAILABLE;
    return v2->write_typed(name, type_id, data, size, operation);
}

#endif
