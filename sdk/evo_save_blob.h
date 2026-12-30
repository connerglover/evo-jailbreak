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
/* Format v1: four 255-byte chunks per bank, two banks, and an 11-byte root.
 * Root payload: "EVB1", bank (0 or 1), little-endian u16 length, little-endian
 * CRC32 of the assembled value (IEEE reflected polynomial 0xedb88320).
 * The underlying EVS1 records provide their own per-chunk CRC32. These
 * constants describe the on-flash format and must stay fixed for v1. */
#define EVO_SAVE_BLOB_FORMAT_VERSION 1u
#define EVO_SAVE_BLOB_CHUNK_BYTES 255u
#define EVO_SAVE_BLOB_CHUNKS_PER_BANK 4u
#define EVO_SAVE_BLOB_BANKS 2u
#define EVO_SAVE_BLOB_ROOT_BYTES 11u
#define EVO_SAVE_BLOB_MAX_BYTES \
    (EVO_SAVE_BLOB_CHUNK_BYTES * EVO_SAVE_BLOB_CHUNKS_PER_BANK)

/* Return the blob length or an evo_save_result error. A null destination with
 * zero capacity queries length after validating every chunk and its CRC32.
 * The destination is left unchanged if any validation fails. A missing root
 * returns EVO_SAVE_NOT_FOUND; an unsupported format version, missing chunk,
 * wrong chunk length, or bad checksum returns EVO_SAVE_CONFLICT. */
int32_t evo_save_blob_read(const char *base, void *destination,
                           uint32_t capacity);

/* Write the inactive bank first, verify its chunks, then publish the root.
 * An interrupted chunk write before root publication leaves the old bank
 * selected. A retry with the same data resumes the inactive bank. A failed
 * root publication must be inspected before another write. Repeating an
 * unchanged value returns EVO_SAVE_UNCHANGED. */
int32_t evo_save_blob_write(const char *base, const void *data,
                            uint32_t length);

#endif
