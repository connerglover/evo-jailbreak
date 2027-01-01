#ifndef EVO_PROGRAM_V3_H
#define EVO_PROGRAM_V3_H

#include "evo_program_v2.h"
#include "evo_var_write_request.h"

/* Emulator-only typed request extension. The v1 and v2 tables are unchanged
 * prefixes. A caller must check the full table size, version, capability and
 * pointer; the original v1 write_var remains null.
 */
#define EVO_PROGRAM_ABI_V3 3u
#define EVO_V3_CAP_REPLACE_LIST_ONE 1u
#define EVO_V3_CAP_REPLACE_APPVAR_ONE 2u

typedef struct evo_program_api_v3 {
    evo_program_api_v2 v2;
    uint32_t version;
    uint32_t capabilities;
    int32_t (*write_request)(const void *request, uint32_t bytes);
} evo_program_api_v3;

EVO_INLINE int32_t evo_write_request_v3(const evo_program_api_v1 *api,
                                        const void *request, uint32_t bytes) {
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v3))
        return EVO_PROGRAM_UNAVAILABLE;
    const evo_program_api_v3 *v3 = (const evo_program_api_v3 *)api;
    if (v3->version != EVO_PROGRAM_ABI_V3 || !v3->write_request)
        return EVO_PROGRAM_UNAVAILABLE;
    if (!request || bytes < EVO_WRITE_REQUEST_HEADER_BYTES ||
            bytes > EVO_WRITE_REQUEST_MAX_BYTES)
        return EVO_PROGRAM_BAD_ARGUMENT;
    const evo_var_write_request_v1 *header =
        (const evo_var_write_request_v1 *)request;
    uint32_t needed;
    if (header->operation == EVO_WRITE_REPLACE_LIST_ONE)
        needed = EVO_V3_CAP_REPLACE_LIST_ONE;
    else if (header->operation == EVO_WRITE_REPLACE_APPVAR_ONE)
        needed = EVO_V3_CAP_REPLACE_APPVAR_ONE;
    else
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (!(v3->capabilities & needed)) return EVO_PROGRAM_UNAVAILABLE;
    return v3->write_request(request, bytes);
}

#endif
