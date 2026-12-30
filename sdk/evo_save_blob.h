#ifndef EVO_SAVE_BLOB_H
#define EVO_SAVE_BLOB_H

#include <stdint.h>

/* Experimental banked Archive save for OS 7.1.0.4421.
 * One blob spans up to four 255-byte save records. The inactive bank is
 * completed before an 11-byte root record selects it. Base names are 1..5
 * uppercase letters, and each blob uses distinct A/B chunk banks.
 * Link evo_save_blob.c, evo_save.c, evo_archive_write.c, and
 * evo_archive_replace.c. Foreground App callbacks only; emulator evidence.
 */
#define EVO_SAVE_BLOB_MAX_BYTES 1020u

/* Return the blob length or an evo_save_result error. A null destination with
 * zero capacity queries length after validating every chunk and its CRC32.
 * The destination is left unchanged if any validation fails. */
int32_t evo_save_blob_read(const char *base, void *destination,
                           uint32_t capacity);

/* Write the inactive bank first, verify its chunks, then publish the root.
 * An interrupted write before root publication leaves the old bank selected.
 * Repeating an unchanged value returns EVO_SAVE_UNCHANGED. */
int32_t evo_save_blob_write(const char *base, const void *data,
                            uint32_t length);

#endif
