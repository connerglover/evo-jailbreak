#ifndef EVO_RAM_APPVAR_READ_H
#define EVO_RAM_APPVAR_READ_H

#include "evo_program.h"

/* OS 7.1.0.4421 only. Read the exact 492-byte RAM EzDcSave body observed in
 * the EasyData fixture. This does not accept arbitrary AppVar names or shapes,
 * and it does not enable the runner's read_var callback.
 */
#define EVO_RAM_EZDC_SAVE_BYTES 492u

EVO_INLINE int32_t evo_ram_read_ezdc_save(const char *name, void *destination,
                                          uint32_t capacity) {
    if (!name || (!destination && capacity)) return EVO_PROGRAM_BAD_ARGUMENT;
    const char wanted[] = "EzDcSave";
    for (uint32_t i = 0; i < sizeof(wanted); ++i)
        if (name[i] != wanted[i]) return EVO_PROGRAM_BAD_ARGUMENT;
    if (*(volatile uint32_t *)0x00382504u != 0xf0002500u ||
            *(volatile uint32_t *)0x00384a5cu != 0xb08db5f0u)
        return EVO_PROGRAM_UNAVAILABLE;
    uint32_t manager_at = *(volatile uint32_t *)0x00392aa0u;
    if (manager_at < 0x20000000u || manager_at > 0x2017ffc0u ||
            (manager_at & 3u)) return EVO_PROGRAM_UNAVAILABLE;
    const volatile uint32_t *manager =
        (const volatile uint32_t *)(uintptr_t)manager_at;
    uint32_t start = manager[12], end = manager[11];
    if (start < 0x20100004u || end > 0x20180000u || start >= end ||
            end - start > 4096u || ((start | end) & 3u))
        return EVO_PROGRAM_UNAVAILABLE;
    const uint16_t wanted_name[8] = {
        0xe804u, 0x007au, 0xe803u, 0x0063u,
        0xe812u, 0x0061u, 0x0076u, 0x0065u
    };
    uint32_t found = 0u;
    for (uint32_t slot = start + 4u; slot < end; slot += 4u) {
        uint32_t meta_at = *(volatile uint32_t *)(uintptr_t)slot;
        if (meta_at < 0x20100000u || meta_at > 0x2017ffd0u ||
                (meta_at & 3u)) continue;
        const volatile uint32_t *meta =
            (const volatile uint32_t *)(uintptr_t)meta_at;
        if (meta[1] != 0u || meta[4] != slot - 4u) continue;
        const volatile uint16_t *tokens =
            (const volatile uint16_t *)(uintptr_t)(meta_at + 24u);
        uint32_t same = 1u;
        for (uint32_t i = 0; i < 8u; ++i)
            same &= tokens[i] == wanted_name[i];
        if (!same) continue;
        if (meta[0] != 0x0a11u || meta[2] != 0x802u || found)
            return EVO_PROGRAM_UNAVAILABLE;
        found = slot;
    }
    if (!found) return EVO_PROGRAM_UNAVAILABLE;
    uint32_t body_at = *(volatile uint32_t *)(uintptr_t)(found - 4u);
    if (body_at < 0x20100000u || body_at > 0x2017fe00u ||
            (body_at & 3u)) return EVO_PROGRAM_UNAVAILABLE;
    const volatile uint32_t *body =
        (const volatile uint32_t *)(uintptr_t)body_at;
    if (body[0] != 0x445a4508u || body[1] != 1u ||
            body[2] != 488u || body[3] != 24u || body[4] != 464u)
        return EVO_PROGRAM_UNAVAILABLE;
    if (!destination && !capacity) return EVO_RAM_EZDC_SAVE_BYTES;
    if (capacity < EVO_RAM_EZDC_SAVE_BYTES) return EVO_PROGRAM_BAD_ARGUMENT;
    const volatile uint8_t *source =
        (const volatile uint8_t *)(uintptr_t)body_at;
    uint8_t *target = (uint8_t *)destination;
    for (uint32_t i = 0; i < EVO_RAM_EZDC_SAVE_BYTES; ++i)
        target[i] = source[i];
    return EVO_RAM_EZDC_SAVE_BYTES;
}

#endif
