#ifndef EVO_SAVE_H
#define EVO_SAVE_H

#include <stdint.h>

/* Experimental two-slot Archive save format for OS 7.1.0.4421.
 * Base names are 1..7 uppercase letters; the library appends A or B.
 * Payloads are 0..255 bytes. A source record stores sequence, length, CRC32,
 * and hex payload in a comment-only archived Python variable.
 * Calls must run in the foreground App callback. Emulator evidence only.
 */
#define EVO_SAVE_MAX_BYTES 255u

enum evo_save_result {
    EVO_SAVE_UNCHANGED = 0,
    EVO_SAVE_WRITTEN = 1,
    EVO_SAVE_INVALID = -1,
    EVO_SAVE_NOT_FOUND = -2,
    EVO_SAVE_CONFLICT = -3,
    EVO_SAVE_FLASH_ERROR = -4,
};

/* Return payload length, or a negative result. Null destination with zero
 * capacity queries length. A short destination is left unchanged. */
int32_t evo_save_read(const char *base, void *destination, uint32_t capacity);

/* Append a new version and retire the older exact record. Repeating the same
 * value is idempotent. A previously interrupted two-active update is settled
 * before a new value is written. */
int32_t evo_save_write(const char *base, const void *data, uint32_t length);

#endif
