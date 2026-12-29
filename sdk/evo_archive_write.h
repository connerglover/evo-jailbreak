#ifndef EVO_ARCHIVE_WRITE_H
#define EVO_ARCHIVE_WRITE_H

#include <stdint.h>

/* Experimental OS 7.1.0.4421 Archive writer. Emulator evidence only.
 * Link evo_archive_write.c explicitly; it is not part of the EVOP v1 ABI.
 * Append one new archived Python variable from CRLF source bytes. The source
 * must contain no NUL, be 1..256 bytes, and make the record word aligned.
 * The caller must only run this from the foreground App callback.
 * Existing active names are never replaced or retired.
 */
enum evo_archive_append_result {
    EVO_ARCHIVE_ALREADY_PRESENT = 0,
    EVO_ARCHIVE_APPENDED = 1,
    EVO_ARCHIVE_INVALID = -1,
    EVO_ARCHIVE_UNAVAILABLE = -2,
    EVO_ARCHIVE_CONFLICT = -3,
    EVO_ARCHIVE_FLASH_ERROR = -4,
};

int32_t evo_archive_append_python_experimental(const char *name,
                                                const uint8_t *source,
                                                uint32_t source_bytes);

#endif
