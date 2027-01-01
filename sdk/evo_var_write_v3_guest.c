/* Experimental OS 7.1 EVWR guest service. Include after evo_program_v3.h and
 * evo_ram_list.h in the disposable runner build. No production runner uses it.
 */

static __attribute__((always_inline)) inline uint16_t evwr_u16(const uint8_t *bytes) {
    return (uint16_t)((uint16_t)bytes[0] | ((uint16_t)bytes[1] << 8));
}

static __attribute__((always_inline)) inline int32_t evwr_list(const evo_var_write_request_v1 *header,
                         const uint8_t *old_body, const uint8_t *new_body,
                         const char name[9]) {
    uint32_t length = header->object_bytes / 2u;
    if (header->type_id != EVO_WRITE_TYPE_LIST ||
            header->name_length != 5u || header->object_bytes < 2u ||
            header->object_bytes > 16u || (header->object_bytes & 1u) ||
            header->expected_bytes != header->object_bytes ||
            header->replacement_bytes != header->object_bytes ||
            header->offset >= length) return EVO_PROGRAM_BAD_ARGUMENT;
    for (uint32_t at = 0; at < 5u; ++at)
        if (name[at] < 'A' || name[at] > 'Z')
            return EVO_PROGRAM_BAD_ARGUMENT;
    uint16_t old_values[8], new_values[8];
    uint16_t old_tokens[26], new_tokens[26], found[26], elements = 0u;
    uint32_t positions[8], count = 1u, changed = 0u;
    old_tokens[0] = new_tokens[0] = 0xe5u;
    for (uint32_t at = 0; at < length; ++at) {
        old_values[at] = evwr_u16(old_body + 2u * at);
        new_values[at] = evwr_u16(new_body + 2u * at);
        if (old_values[at] > 999u || new_values[at] > 999u ||
                (old_values[at] == 0u) != (new_values[at] == 0u))
            return EVO_PROGRAM_BAD_ARGUMENT;
        if (old_values[at] != new_values[at]) {
            if (at != header->offset || changed++) return EVO_PROGRAM_BAD_ARGUMENT;
        }
    }
    for (uint32_t reverse = length; reverse > 0u; --reverse) {
        uint32_t at = reverse - 1u;
        positions[at] = count;
        old_tokens[count] = old_values[at];
        new_tokens[count++] = new_values[at];
        if (old_values[at]) {
            old_tokens[count] = new_tokens[count] = 1u;
            ++count;
        }
        old_tokens[count] = new_tokens[count] = 31u;
        ++count;
    }
    old_tokens[count] = new_tokens[count] = 0xd9u;
    ++count;
    if (evo_archive_info(name, 0) >= 0) return EVO_PROGRAM_UNAVAILABLE;
    if (evo_ram_list_tokens(name, found, 26u, &elements) != (int32_t)count ||
            elements != length) return EVO_PROGRAM_UNAVAILABLE;
    uint32_t same_old = 1u, same_new = 1u;
    for (uint32_t at = 0; at < count; ++at) {
        same_old &= found[at] == old_tokens[at];
        same_new &= found[at] == new_tokens[at];
    }
    if (same_new) return 0;
    if (!same_old) return EVO_PROGRAM_UNAVAILABLE;
    uint32_t name_length = 0u;
    int32_t slot = evo_ram_object_slot(name, 5u, 0xe836u, 0x611u,
                                       0x602u, &name_length);
    if (slot < 0 || name_length != 5u || (uint32_t)slot < 0x20100004u)
        return EVO_PROGRAM_UNAVAILABLE;
    uint32_t body_at = *(volatile uint32_t *)(uintptr_t)((uint32_t)slot - 4u);
    if (body_at < 0x20100000u || body_at > 0x2017ffe0u || (body_at & 3u) ||
            count > (0x20180000u - body_at - 8u) / 2u ||
            *(volatile uint32_t *)(uintptr_t)body_at !=
                ((length << 16) | 0x0102u) ||
            *(volatile uint32_t *)(uintptr_t)(body_at + 4u) != count)
        return EVO_PROGRAM_UNAVAILABLE;
    uintptr_t live_start = body_at + 8u, live_end = live_start + count * 2u;
    if (((uintptr_t)old_body < live_end &&
                (uintptr_t)old_body + header->object_bytes > live_start) ||
            ((uintptr_t)new_body < live_end &&
                (uintptr_t)new_body + header->object_bytes > live_start))
        return EVO_PROGRAM_BAD_ARGUMENT;
    volatile uint16_t *live = (volatile uint16_t *)(uintptr_t)(body_at + 8u);
    for (uint32_t at = 0; at < count; ++at)
        if (live[at] != old_tokens[at]) return EVO_PROGRAM_UNAVAILABLE;
    if (changed) live[positions[header->offset]] = new_values[header->offset];
    return changed ? 1 : 0;
}

#define EVWR_APP_MATCH(named) ((named)[0] == 0xe804u && \
    (named)[1] == 0x007au && (named)[2] == 0xe803u && \
    (named)[3] == 0x0063u && (named)[4] == 0xe812u && \
    (named)[5] == 0x0061u && (named)[6] == 0x0076u && \
    (named)[7] == 0x0065u)

static __attribute__((always_inline)) inline int32_t evwr_appvar(const evo_var_write_request_v1 *header,
                           const uint8_t *old_body, const uint8_t *new_body,
                           const char name[9]) {
    if (header->type_id != EVO_WRITE_TYPE_APPVAR ||
            header->name_length != 8u ||
            name[0] != 'E' || name[1] != 'z' || name[2] != 'D' ||
            name[3] != 'c' || name[4] != 'S' || name[5] != 'a' ||
            name[6] != 'v' || name[7] != 'e' ||
            header->object_bytes != 492u ||
            header->expected_bytes != 492u ||
            header->replacement_bytes != 492u ||
            header->offset < 32u || header->offset >= 492u)
        return EVO_PROGRAM_BAD_ARGUMENT;
    uint32_t changed = 0u;
    for (uint32_t at = 0; at < 492u; ++at)
        if (old_body[at] != new_body[at]) {
            if (at != header->offset || changed++) return EVO_PROGRAM_BAD_ARGUMENT;
        }
    /* The v2 probe established this exact AppVar name and OS body shape. */
    uint32_t cursor = 0x00ffffd4u, ended = 0u;
    for (uint32_t index = 0; index < 2048u &&
            cursor >= 0x00680000u + 44u; ++index) {
        const uint32_t *row = (const uint32_t *)(uintptr_t)cursor;
        if (row[0] == 0xffffffffu) { ended = 1u; break; }
        if (row[0] != 0x23455432u || !row[4] ||
                row[4] > cursor - 0x00680000u - 44u)
            return EVO_PROGRAM_UNAVAILABLE;
        uint32_t padded = (row[4] + 3u) & ~3u;
        if (padded > cursor - 0x00680000u - 44u)
            return EVO_PROGRAM_UNAVAILABLE;
        const uint16_t *named = (const uint16_t *)(uintptr_t)(cursor + 28u);
        if (((const uint8_t *)row)[4] == 255u && EVWR_APP_MATCH(named))
            return EVO_PROGRAM_UNAVAILABLE;
        cursor -= padded + 44u;
    }
    if (!ended || *(volatile uint32_t *)0x00382504u != 0xf0002500u ||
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
    uint32_t found = 0u;
    for (uint32_t slot = start + 4u; slot < end; slot += 4u) {
        uint32_t meta_at = *(volatile uint32_t *)(uintptr_t)slot;
        if (meta_at < 0x20100000u || meta_at > 0x2017ffd0u ||
                (meta_at & 3u)) continue;
        const volatile uint32_t *meta =
            (const volatile uint32_t *)(uintptr_t)meta_at;
        if (meta[1] != 0u || meta[4] != slot - 4u) continue;
        const volatile uint16_t *named =
            (const volatile uint16_t *)(uintptr_t)(meta_at + 24u);
        if (EVWR_APP_MATCH(named)) {
            if (meta[0] != 0x0a11u || meta[2] != 0x802u || found)
                return EVO_PROGRAM_UNAVAILABLE;
            found = slot;
        }
    }
    if (!found || found < 0x20100004u) return EVO_PROGRAM_UNAVAILABLE;
    uint32_t body_at = *(volatile uint32_t *)(uintptr_t)(found - 4u);
    if (body_at < 0x20100000u || body_at > 0x2017fe00u || (body_at & 3u) ||
            492u > 0x20180000u - body_at)
        return EVO_PROGRAM_UNAVAILABLE;
    const volatile uint32_t *words =
        (const volatile uint32_t *)(uintptr_t)body_at;
    if (words[0] != 0x445a4508u || words[1] != 1u || words[2] != 488u ||
            words[3] != 24u || words[4] != 464u)
        return EVO_PROGRAM_UNAVAILABLE;
    volatile uint8_t *live = (volatile uint8_t *)(uintptr_t)body_at;
    if ((uintptr_t)old_body < body_at + 492u &&
            (uintptr_t)old_body + 492u > body_at)
        return EVO_PROGRAM_BAD_ARGUMENT;
    if ((uintptr_t)new_body < body_at + 492u &&
            (uintptr_t)new_body + 492u > body_at)
        return EVO_PROGRAM_BAD_ARGUMENT;
    uint32_t same_old = 1u, same_new = 1u;
    for (uint32_t at = 0; at < 492u; ++at) {
        same_old &= live[at] == old_body[at];
        same_new &= live[at] == new_body[at];
    }
    if (same_new) return 0;
    if (!same_old) return EVO_PROGRAM_UNAVAILABLE;
    /* No callback or allocator call is allowed between the full compare and
     * this one-byte write. */
    if (changed) live[header->offset] = new_body[header->offset];
    return changed ? 1 : 0;
}

__attribute__((used, noinline))
static int32_t runner_write_request_v3(const void *request, uint32_t bytes) {
    uintptr_t at = (uintptr_t)request;
    if (!request || bytes < EVO_WRITE_REQUEST_HEADER_BYTES ||
            bytes > EVO_WRITE_REQUEST_MAX_BYTES ||
            at < 0x20100000u || at > 0x20180000u - bytes || (at & 3u))
        return EVO_PROGRAM_BAD_ARGUMENT;
    const evo_var_write_request_v1 *header =
        (const evo_var_write_request_v1 *)request;
    if (header->magic != EVO_WRITE_REQUEST_MAGIC ||
            header->version != EVO_WRITE_REQUEST_VERSION ||
            header->header_bytes != EVO_WRITE_REQUEST_HEADER_BYTES ||
            header->storage != EVO_WRITE_STORAGE_RAM ||
            header->expected_mode != EVO_WRITE_EXPECT_EXACT ||
            header->object_bytes != header->replacement_bytes ||
            header->expected_bytes > EVO_WRITE_REQUEST_MAX_OBJECT_BYTES ||
            header->replacement_bytes > EVO_WRITE_REQUEST_MAX_OBJECT_BYTES ||
            bytes != EVO_WRITE_REQUEST_HEADER_BYTES +
                     header->expected_bytes + header->replacement_bytes ||
            header->reserved[0] || header->reserved[1] || header->reserved[2] ||
            !header->name_length || header->name_length > 8u)
        return EVO_PROGRAM_BAD_ARGUMENT;
    char name[9];
    for (uint32_t i = 0; i < 8u; ++i) {
        uint8_t letter = header->name[i];
        if (i >= header->name_length && letter)
            return EVO_PROGRAM_BAD_ARGUMENT;
        name[i] = (char)letter;
    }
    name[header->name_length] = 0;
    const uint8_t *old_body = (const uint8_t *)request +
                              EVO_WRITE_REQUEST_HEADER_BYTES;
    const uint8_t *new_body = old_body + header->expected_bytes;
    if (header->operation == EVO_WRITE_REPLACE_LIST_ONE)
        return evwr_list(header, old_body, new_body, name);
    if (header->operation == EVO_WRITE_REPLACE_APPVAR_ONE)
        return evwr_appvar(header, old_body, new_body, name);
    return EVO_PROGRAM_BAD_ARGUMENT; /* CREATE_LIST is not enabled. */
}
