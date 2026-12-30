#include "evo_save.h"

#include "evo_archive_write.h"
#include "evo_program.h"

#include <stdint.h>

typedef struct save_slot {
    const uint8_t *source;
    const uint8_t *payload_hex;
    uint32_t source_bytes;
    uint32_t sequence;
    uint32_t length;
    uint32_t present;
} save_slot;

static uint8_t pending_source[576];

static uint32_t read32(const uint8_t *where) {
    return (uint32_t)where[0] | ((uint32_t)where[1] << 8) |
           ((uint32_t)where[2] << 16) | ((uint32_t)where[3] << 24);
}

static int32_t hex(uint8_t digit) {
    if (digit >= '0' && digit <= '9') return digit - '0';
    if (digit >= 'a' && digit <= 'f') return digit - 'a' + 10;
    return -1;
}

static uint32_t parse_hex(const uint8_t *text, uint32_t digits,
                          uint32_t *value) {
    uint32_t number = 0;
    for (uint32_t at = 0; at < digits; ++at) {
        int32_t digit = hex(text[at]);
        if (digit < 0) return 0;
        number = (number << 4) | (uint32_t)digit;
    }
    *value = number;
    return 1;
}

static uint32_t crc_byte(uint32_t crc, uint8_t byte) {
    crc ^= byte;
    for (uint32_t bit = 0; bit < 8u; ++bit)
        crc = (crc >> 1) ^ ((crc & 1u) ? 0xedb88320u : 0u);
    return crc;
}

static uint32_t valid_base(const char *base, char names[2][9],
                           uint32_t *name_bytes) {
    if (!base) return 0;
    uint32_t size = 0;
    while (size < 8u && base[size]) {
        if (base[size] < 'A' || base[size] > 'Z') return 0;
        names[0][size] = base[size];
        names[1][size] = base[size];
        ++size;
    }
    if (!size || size > 7u) return 0;
    names[0][size] = 'A';
    names[1][size] = 'B';
    names[0][size + 1u] = 0;
    names[1][size + 1u] = 0;
    *name_bytes = size + 1u;
    return 1;
}

static int32_t read_slot(const char *name, uint32_t name_bytes,
                         save_slot *out) {
    out->present = 0;
    const uint8_t *raw = 0;
    uint32_t type = 0;
    int32_t raw_bytes = evo_archive_locate(name, &raw, &type);
    if (raw_bytes == EVO_PROGRAM_UNAVAILABLE) return 0;
    if (raw_bytes < 0 || type != 17u ||
            raw_bytes < (int32_t)(26u + name_bytes + 29u) ||
            raw_bytes > (int32_t)(26u + name_bytes + sizeof(pending_source)))
        return EVO_SAVE_CONFLICT;
    if (read32(raw) != 1u || read32(raw + 4u) != 0x1101u ||
            read32(raw + 8u) != 0x113u ||
            read32(raw + 12u) != (uint32_t)raw_bytes - 8u ||
            read32(raw + 16u) != name_bytes ||
            raw[20u + name_bytes] != 0u || raw[raw_bytes - 1u] != 0u)
        return EVO_SAVE_CONFLICT;
    for (uint32_t at = 0; at < name_bytes; ++at)
        if (raw[20u + at] != (uint8_t)name[at]) return EVO_SAVE_CONFLICT;
    uint32_t source_bytes = (uint32_t)raw_bytes - 26u - name_bytes;
    if (read32(raw + 21u + name_bytes) != (0x02000000u | source_bytes))
        return EVO_SAVE_CONFLICT;
    const uint8_t *source = raw + 25u + name_bytes;
    if (source[0] != '#' || source[1] != 'E' || source[2] != 'V' ||
            source[3] != 'S' || source[4] != '1' || source[5] != ':' ||
            source[14] != ':' || source[17] != ':' || source[26] != ':')
        return EVO_SAVE_CONFLICT;
    uint32_t sequence = 0, length = 0, checksum = 0;
    if (!parse_hex(source + 6u, 8u, &sequence) || !sequence ||
            !parse_hex(source + 15u, 2u, &length) ||
            !parse_hex(source + 18u, 8u, &checksum) ||
            length > EVO_SAVE_MAX_BYTES ||
            29u + 2u * length > source_bytes)
        return EVO_SAVE_CONFLICT;
    const uint8_t *payload_hex = source + 27u;
    uint32_t crc = 0xffffffffu;
    for (uint32_t at = 0; at < length; ++at) {
        uint32_t value = 0;
        if (!parse_hex(payload_hex + 2u * at, 2u, &value))
            return EVO_SAVE_CONFLICT;
        crc = crc_byte(crc, (uint8_t)value);
    }
    if ((crc ^ 0xffffffffu) != checksum ||
            source[27u + 2u * length] != '\r' ||
            source[28u + 2u * length] != '\n')
        return EVO_SAVE_CONFLICT;
    for (uint32_t at = 29u + 2u * length; at < source_bytes; ++at)
        if (source[at] != ' ') return EVO_SAVE_CONFLICT;
    out->source = source;
    out->payload_hex = payload_hex;
    out->source_bytes = source_bytes;
    out->sequence = sequence;
    out->length = length;
    out->present = 1;
    return 0;
}

static int32_t choose(const save_slot slots[2]) {
    if (!slots[0].present && !slots[1].present) return -1;
    if (!slots[0].present) return 1;
    if (!slots[1].present) return 0;
    if (slots[0].sequence == slots[1].sequence) return -2;
    return (int32_t)(slots[1].sequence - slots[0].sequence) > 0 ? 1 : 0;
}

static int32_t load(const char *base, char names[2][9],
                    save_slot slots[2], uint32_t *name_bytes) {
    if (!valid_base(base, names, name_bytes)) return EVO_SAVE_INVALID;
    for (uint32_t at = 0; at < 2u; ++at) {
        int32_t result = read_slot(names[at], *name_bytes, &slots[at]);
        if (result < 0) return result;
    }
    return 0;
}

static uint32_t same_payload(const save_slot *slot,
                             const uint8_t *data, uint32_t length) {
    if (slot->length != length) return 0;
    for (uint32_t at = 0; at < length; ++at) {
        uint32_t value = 0;
        if (!parse_hex(slot->payload_hex + 2u * at, 2u, &value) ||
                value != data[at]) return 0;
    }
    return 1;
}

static uint8_t hex_digit(uint32_t value) {
    return (uint8_t)(value < 10u ? '0' + value : 'a' + value - 10u);
}

static void emit_hex(uint8_t *out, uint32_t value, uint32_t digits) {
    for (uint32_t at = 0; at < digits; ++at)
        out[at] = hex_digit((value >> ((digits - 1u - at) * 4u)) & 15u);
}

static uint32_t encode_source(uint32_t name_bytes, uint32_t sequence,
                              const uint8_t *data, uint32_t length) {
    uint8_t *out = pending_source;
    out[0] = '#'; out[1] = 'E'; out[2] = 'V';
    out[3] = 'S'; out[4] = '1'; out[5] = ':';
    emit_hex(out + 6u, sequence, 8u);
    out[14] = ':';
    emit_hex(out + 15u, length, 2u);
    out[17] = ':';
    uint32_t crc = 0xffffffffu;
    for (uint32_t at = 0; at < length; ++at)
        crc = crc_byte(crc, data[at]);
    emit_hex(out + 18u, crc ^ 0xffffffffu, 8u);
    out[26] = ':';
    for (uint32_t at = 0; at < length; ++at)
        emit_hex(out + 27u + at * 2u, data[at], 2u);
    uint32_t size = 27u + length * 2u;
    out[size++] = '\r';
    out[size++] = '\n';
    while ((26u + name_bytes + size) & 3u) out[size++] = ' ';
    return size;
}

int32_t evo_save_read(const char *base, void *destination, uint32_t capacity) {
    char names[2][9];
    save_slot slots[2];
    uint32_t name_bytes = 0;
    int32_t result = load(base, names, slots, &name_bytes);
    if (result < 0) return result;
    int32_t selected = choose(slots);
    if (selected == -1) return EVO_SAVE_NOT_FOUND;
    if (selected < 0) return EVO_SAVE_CONFLICT;
    const save_slot *slot = &slots[selected];
    if ((!destination && capacity) || (destination && capacity < slot->length))
        return EVO_SAVE_INVALID;
    if (destination) {
        uint8_t *out = (uint8_t *)destination;
        for (uint32_t at = 0; at < slot->length; ++at) {
            uint32_t value = 0;
            parse_hex(slot->payload_hex + 2u * at, 2u, &value);
            out[at] = (uint8_t)value;
        }
    }
    return (int32_t)slot->length;
}

int32_t evo_save_write(const char *base, const void *data, uint32_t length) {
    if (length > EVO_SAVE_MAX_BYTES || (!data && length))
        return EVO_SAVE_INVALID;
    char names[2][9];
    save_slot slots[2];
    uint32_t name_bytes = 0;
    int32_t result = load(base, names, slots, &name_bytes);
    if (result < 0) return result;
    int32_t selected = choose(slots);
    if (selected == -2) return EVO_SAVE_CONFLICT;
    uint32_t settled = 0;
    if (slots[0].present && slots[1].present) {
        uint32_t older = (uint32_t)(1 - selected);
        result = evo_archive_replace_python_experimental(
            names[older], slots[older].source, slots[older].source_bytes,
            names[selected], slots[selected].source, slots[selected].source_bytes);
        if (result < 0) return result;
        slots[older].present = 0;
        settled = 1;
    }
    const uint8_t *bytes = (const uint8_t *)data;
    if (selected >= 0 && same_payload(&slots[selected], bytes, length))
        return settled ? EVO_SAVE_WRITTEN : EVO_SAVE_UNCHANGED;
    uint32_t target = selected < 0 ? 0u : (uint32_t)(1 - selected);
    uint32_t sequence = selected < 0 ? 1u : slots[selected].sequence + 1u;
    if (!sequence) sequence = 1u;
    uint32_t source_bytes = encode_source(name_bytes, sequence, bytes, length);
    if (source_bytes > sizeof(pending_source)) return EVO_SAVE_INVALID;
    if (selected < 0)
        result = evo_archive_append_python_experimental(
            names[target], pending_source, source_bytes);
    else
        result = evo_archive_replace_python_experimental(
            names[selected], slots[selected].source, slots[selected].source_bytes,
            names[target], pending_source, source_bytes);
    if (result < 0) return result;
    save_slot check;
    if (read_slot(names[target], name_bytes, &check) < 0 ||
            !check.present || check.sequence != sequence ||
            !same_payload(&check, bytes, length)) return EVO_SAVE_FLASH_ERROR;
    return EVO_SAVE_WRITTEN;
}
