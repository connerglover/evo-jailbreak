#ifndef EVO_PROGRAM_V2_APPVAR_H
#define EVO_PROGRAM_V2_APPVAR_H

#include "evo_program_v2.h"

/* Emulator-only extension of the experimental v2 table. The callback layout
 * is unchanged; another capability and operation select the narrow AppVar
 * service. The current OS helper accepts only EzDcSave and byte offset 200.
 */
#define EVO_RAM_VAR_APPVAR 8u

EVO_INLINE int32_t evo_write_appvar_byte200(const evo_program_api_v1 *api,
                                            const char *name,
                                            const uint8_t pair[2]) {
    return evo_write_typed_v2(api, name, EVO_RAM_VAR_APPVAR, pair, 2u,
                              EVO_V2_OP_APPVAR_BYTE200);
}

/* Body bytes 32..491 are mutable payload in the checked 492-byte EzDcSave
 * fixture. The runner validates the format and the offset again. The wrapper
 * only packs the typed request; it does not expose a general AppVar writer.
 */
EVO_INLINE int32_t evo_write_appvar_byte_at(const evo_program_api_v1 *api,
                                           const char *name, uint16_t offset,
                                           uint8_t expected,
                                           uint8_t replacement) {
    uint8_t request[4] = {(uint8_t)offset, (uint8_t)(offset >> 8),
                          expected, replacement};
    return evo_write_typed_v2(api, name, EVO_RAM_VAR_APPVAR, request,
                              sizeof(request), EVO_V2_OP_APPVAR_OFFSET);
}

#endif
