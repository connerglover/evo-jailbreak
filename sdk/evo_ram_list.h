#ifndef EVO_RAM_LIST_H
#define EVO_RAM_LIST_H

#include "evo_program.h"

/* OS 7.1.0.4421 only. Replace values in an existing RAM integer list while
 * preserving its token count and zero/nonzero shape. A fixed five-letter name
 * and 1..8 values in 0..999 are supported. No object allocation occurs.
 * Returns length on update, 0 if replacement is already present, BAD_ARGUMENT
 * for unsupported input, or UNAVAILABLE if the live object differs.
 */
EVO_INLINE int32_t evo_ram_list_replace_small_ints(
    const char *name, const uint16_t *expected,
    const uint16_t *replacement, uint32_t length) {
    if (!name || !expected || !replacement || length < 1u || length > 8u)
        return EVO_PROGRAM_BAD_ARGUMENT;
    for (uint32_t at = 0; at < 5u; ++at)
        if (name[at] < 'A' || name[at] > 'Z') return EVO_PROGRAM_BAD_ARGUMENT;
    if (name[5] != 0) return EVO_PROGRAM_BAD_ARGUMENT;
    uint16_t old_tokens[26], new_tokens[26], found[26], elements = 0;
    uint32_t positions[8], count = 1u;
    old_tokens[0] = new_tokens[0] = 0xe5u;
    for (uint32_t reverse = length; reverse > 0u; --reverse) {
        uint32_t index = reverse - 1u;
        uint16_t old_value = expected[index], new_value = replacement[index];
        if (old_value > 999u || new_value > 999u ||
                (old_value == 0u) != (new_value == 0u))
            return EVO_PROGRAM_BAD_ARGUMENT;
        positions[index] = count;
        old_tokens[count] = old_value;
        new_tokens[count++] = new_value;
        if (old_value) {
            old_tokens[count] = new_tokens[count] = 1u;
            ++count;
        }
        old_tokens[count] = new_tokens[count] = 31u;
        ++count;
    }
    old_tokens[count] = new_tokens[count] = 0xd9u;
    ++count;
    int32_t copied = evo_ram_list_tokens(name, found, 26u, &elements);
    if (copied != (int32_t)count || elements != length)
        return EVO_PROGRAM_UNAVAILABLE;
    uint32_t same_new = 1u, same_old = 1u;
    for (uint32_t at = 0; at < count; ++at) {
        same_new &= found[at] == new_tokens[at];
        same_old &= found[at] == old_tokens[at];
    }
    if (same_new) return 0;
    if (!same_old) return EVO_PROGRAM_UNAVAILABLE;
    uint32_t name_length = 0;
    int32_t slot = evo_ram_object_slot(name, 5u, 0xe836u, 0x611u,
                                       0x602u, &name_length);
    if (slot < 0 || (uint32_t)slot < 0x20100004u || name_length != 5u)
        return EVO_PROGRAM_UNAVAILABLE;
    uint32_t body = *(volatile uint32_t *)(uintptr_t)((uint32_t)slot - 4u);
    if (body < 0x20100000u || body > 0x2017ffe0u || (body & 3u) ||
            count > (0x20180000u - body - 8u) / 2u ||
            *(volatile uint32_t *)(uintptr_t)body !=
                ((length << 16) | 0x0102u) ||
            *(volatile uint32_t *)(uintptr_t)(body + 4u) != count)
        return EVO_PROGRAM_UNAVAILABLE;
    volatile uint16_t *live = (volatile uint16_t *)(uintptr_t)(body + 8u);
    for (uint32_t at = 0; at < count; ++at)
        if (live[at] != old_tokens[at]) return EVO_PROGRAM_UNAVAILABLE;
    for (uint32_t at = 0; at < length; ++at)
        live[positions[at]] = replacement[at];
    return (int32_t)length;
}

#endif
