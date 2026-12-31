#ifndef EVO_VAR_WRITE_REQUEST_H
#define EVO_VAR_WRITE_REQUEST_H

#include <stdint.h>

/* Proposed EVOP typed RAM-write request format, version 1. The current runner
 * does not accept this request and ABI 1 write_var must remain null. All
 * integer fields and uint16_t List values are little-endian on the wire.
 * The 40-byte header is followed by expected_bytes, then replacement_bytes.
 */
#define EVO_WRITE_REQUEST_MAGIC 0x52575645u /* "EVWR" */
#define EVO_WRITE_REQUEST_VERSION 1u
#define EVO_WRITE_REQUEST_HEADER_BYTES 40u
#define EVO_WRITE_REQUEST_MAX_OBJECT_BYTES 1024u
#define EVO_WRITE_REQUEST_MAX_BYTES (40u + 2u * 1024u)

#define EVO_WRITE_STORAGE_RAM 1u
#define EVO_WRITE_TYPE_LIST 1u
#define EVO_WRITE_TYPE_APPVAR 8u
#define EVO_WRITE_EXPECT_ABSENT 1u
#define EVO_WRITE_EXPECT_EXACT 2u
#define EVO_WRITE_CREATE_LIST 1u
#define EVO_WRITE_REPLACE_LIST_ONE 2u
#define EVO_WRITE_REPLACE_APPVAR_ONE 3u

typedef struct evo_var_write_request_v1 {
    uint32_t magic;
    uint16_t version;
    uint16_t header_bytes;
    uint16_t operation;
    uint16_t type_id;
    uint16_t storage;
    uint16_t expected_mode;
    uint32_t object_bytes;
    uint32_t offset;
    uint16_t expected_bytes;
    uint16_t replacement_bytes;
    uint8_t name_length;
    uint8_t reserved[3];
    uint8_t name[8];
} evo_var_write_request_v1;

#if defined(__STDC_VERSION__) && __STDC_VERSION__ >= 201112L
_Static_assert(sizeof(evo_var_write_request_v1) == EVO_WRITE_REQUEST_HEADER_BYTES,
               "EVOP write request header size changed");
#endif

#endif
