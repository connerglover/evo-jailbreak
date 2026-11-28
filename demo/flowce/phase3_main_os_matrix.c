/* Read-only OS 7.1.0.4421 Archive matrix bridge. The record structure is
 * checked against guest USB exports, but the Archive scan and its lifetime
 * remain emulator trials until the calculator has run this image. */
#include <stdint.h>

#define FLASH_START 0x00c00000u
#define FLASH_END 0x01000000u
#define META_MAGIC 0x23455432u
#define META_TYPE_MATRIX 8u
#define MAX_ROWS 99u
#define MAX_COLUMNS 99u
#define MAX_BODY_BYTES 131072u
#define MAX_ZERO_TAIL 1024u
#define OPEN 0x00e5u
#define CLOSE 0x00d9u

static const uint8_t *matrix_tokens;
static const uint8_t *matrix_row[MAX_ROWS];
static unsigned matrix_rows, matrix_columns;
static char matrix_name;
volatile unsigned evo_os_matrix_dim_hits;
volatile unsigned evo_os_matrix_element_hits;

static uint16_t half(const uint8_t *p) {
    return (uint16_t)p[0] | ((uint16_t)p[1] << 8);
}

static uint32_t word(const uint8_t *p) {
    return (uint32_t)half(p) | ((uint32_t)half(p + 2) << 16);
}

static int valid_decimal(const uint8_t *p) {
    for (unsigned i = 0; i < 4; ++i) {
        uint16_t digits = half(p + 2u * i);
        for (unsigned j = 0; j < 4; ++j) {
            if ((digits & 15u) > 9u) return 0;
            digits >>= 4;
        }
    }
    /* The most significant decimal digit must be nonzero. */
    if ((half(p + 6) >> 12) == 0) return 0;
    unsigned sign = half(p + 8) & 255u;
    return sign == 1u || sign == 255u;
}

static int next_number(const uint8_t **cursor, const uint8_t *end,
                       double *result) {
    const uint8_t *p = *cursor;
    if (p + 4 <= end && half(p) == 0 && half(p + 2) == 0x1fu) {
        *cursor = p + 4;
        if (result) *result = 0.0;
        return 1;
    }
    if (p + 6 <= end && half(p) != 0 && half(p + 2) == 1u &&
        (half(p + 4) == 0x1fu || half(p + 4) == 0x20u)) {
        if (result) *result = half(p + 4) == 0x20u ? -(double)half(p) : (double)half(p);
        *cursor = p + 6;
        return 1;
    }
    if (p + 12 <= end && half(p + 10) == 0x23u && valid_decimal(p)) {
        if (result) {
            double digits = 0.0;
            for (int i = 3; i >= 0; --i) {
                uint16_t chunk = half(p + 2u * (unsigned)i);
                for (int shift = 12; shift >= 0; shift -= 4)
                    digits = digits * 10.0 + ((chunk >> shift) & 15u);
            }
            int exponent = (int)(int8_t)(half(p + 8) >> 8) - 15;
            while (exponent > 0) { digits *= 10.0; --exponent; }
            while (exponent < 0) { digits /= 10.0; ++exponent; }
            *result = (half(p + 8) & 255u) == 255u ? -digits : digits;
        }
        *cursor = p + 12;
        return 1;
    }
    return 0;
}

static int parse_record(const uint8_t *meta, unsigned wanted,
                        const uint8_t **tokens_out, unsigned *rows_out,
                        unsigned *columns_out, const uint8_t **row_out) {
    if (word(meta) != META_MAGIC || word(meta + 4) != 255u ||
        word(meta + 8) != 0u || word(meta + 12) != META_TYPE_MATRIX ||
        word(meta + 20) != 8u || word(meta + 24) != 2u ||
        word(meta + 28) != 0xe820u + wanted || word(meta + 32) != 0u)
        return 0;
    unsigned total = word(meta + 16);
    if (total < 28u || total > MAX_BODY_BYTES) return 0;
    uintptr_t body_address = (uintptr_t)meta - ((total + 3u) & ~3u);
    if (body_address < FLASH_START) return 0;
    const uint8_t *body = (const uint8_t *)body_address;
    if (word(body) != 0u || word(body + 4) != 0x20090802u ||
        half(body + 8) != 3u || half(body + 14) != 0u) return 0;
    unsigned rows = half(body + 10), columns = half(body + 12);
    unsigned token_words = word(body + 16);
    unsigned data_bytes = total - 22u;
    if (!rows || rows > MAX_ROWS || !columns || columns > MAX_COLUMNS ||
        token_words > data_bytes / 2u) return 0;
    unsigned tail_bytes = data_bytes - 2u * token_words;
    if (tail_bytes < 1u || tail_bytes > MAX_ZERO_TAIL) return 0;
    const uint8_t *tokens = body + 20;
    const uint8_t *cursor = tokens;
    const uint8_t *end = tokens + 2u * token_words;
    for (unsigned i = 0; i < tail_bytes; ++i)
        if (end[i]) return 0;
    if (cursor + 2 > end || half(cursor) != OPEN) return 0;
    cursor += 2;
    for (unsigned row = 0; row < rows; ++row) {
        if (cursor + 2 > end || half(cursor) != OPEN) return 0;
        cursor += 2;
        row_out[row] = cursor;
        for (unsigned col = 0; col < columns; ++col)
            if (!next_number(&cursor, end, 0)) return 0;
        if (cursor + 2 > end || half(cursor) != CLOSE) return 0;
        cursor += 2;
    }
    if (cursor + 2 != end || half(cursor) != CLOSE) return 0;
    *tokens_out = tokens;
    *rows_out = rows;
    *columns_out = columns;
    return 1;
}

int evo_os_matrix_dims(const char *name, int *rows, int *columns) {
    matrix_tokens = 0;
    matrix_name = 0;
    matrix_rows = matrix_columns = 0;
    if (!name || name[0] < 'A' || name[0] > 'J' || name[1]) return 1;
    unsigned wanted = (unsigned)(name[0] - 'A');
    /* Archive grows down. Keep the last valid matching record so a later
     * version at a lower address supersedes an older one. */
    for (uintptr_t address = FLASH_END - 44u; address >= FLASH_START;
         address -= 4u) {
        const uint8_t *meta = (const uint8_t *)address;
        unsigned found_rows, found_columns;
        const uint8_t *found_tokens;
        const uint8_t *found_row[MAX_ROWS];
        if (!parse_record(meta, wanted, &found_tokens, &found_rows,
                          &found_columns, found_row)) continue;
        matrix_tokens = found_tokens;
        matrix_rows = found_rows;
        matrix_columns = found_columns;
        matrix_name = name[0];
        for (unsigned row = 0; row < found_rows; ++row)
            matrix_row[row] = found_row[row];
    }
    if (!matrix_tokens) return 1;
    ++evo_os_matrix_dim_hits;
    if (rows) *rows = (int)matrix_rows;
    if (columns) *columns = (int)matrix_columns;
    return 0;
}

int evo_os_matrix_element(const char *name, int row, int column, double *value) {
    if (!name || !value || name[0] != matrix_name || name[1] ||
        !matrix_tokens || row < 1 || column < 1 ||
        (unsigned)row > matrix_rows || (unsigned)column > matrix_columns)
        return 1;
    const uint8_t *cursor = matrix_row[matrix_rows - (unsigned)row];
    /* OS tokens store rows and cells in reverse display order. */
    unsigned stored_column = matrix_columns - (unsigned)column;
    for (unsigned current = 0; current <= stored_column; ++current) {
        double number;
        if (!next_number(&cursor, (const uint8_t *)FLASH_END, &number)) return 1;
        if (current == stored_column) *value = number;
    }
    ++evo_os_matrix_element_hits;
    return 0;
}
