#ifndef EVO_PROGRAM_V2_APPVAR_H
#define EVO_PROGRAM_V2_APPVAR_H

#include "evo_program_v2.h"

/* Emulator-only extension of the experimental v2 table. The callback layout
 * is unchanged; another capability and operation select the narrow AppVar
 * service. The current OS helper accepts only EzDcSave and byte offset 200.
 */
#define EVO_RAM_VAR_APPVAR 8u
#define EVO_V2_CAP_APPVAR_BYTE200 2u
#define EVO_V2_OP_APPVAR_BYTE200 2u

EVO_INLINE int32_t evo_write_appvar_byte200(const evo_program_api_v1 *api,
                                            const char *name,
                                            const uint8_t pair[2]) {
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v2))
        return EVO_PROGRAM_UNAVAILABLE;
    const evo_program_api_v2 *v2 = (const evo_program_api_v2 *)api;
    if (v2->version != EVO_PROGRAM_ABI_V2 ||
            !(v2->capabilities & EVO_V2_CAP_APPVAR_BYTE200) ||
            !v2->write_typed)
        return EVO_PROGRAM_UNAVAILABLE;
    return v2->write_typed(name, EVO_RAM_VAR_APPVAR, pair, 2u,
                           EVO_V2_OP_APPVAR_BYTE200);
}

#endif
