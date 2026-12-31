# Banked EVOP saves

`sdk/evo_save_blob.c` builds larger persistent values from the existing
guarded 255-byte `evo_save` records. It currently supports 0–1,020 bytes on
OS 7.1.0.4421 in foreground App callbacks. This is an emulator prototype;
it has not run on the calculator.

## Use

Link `evo_save_blob.c`, `evo_save.c`, `evo_archive_write.c`, and
`evo_archive_replace.c` with the EVOP program. Include `evo_save_blob.h` and
`evo_save.h` for the result values.

The buildable example is `sdk/examples/archive_blob_save_project`. Build it
with the normal SDK command:

```text
python tools/evo_sdk.py build sdk/examples/archive_blob_save_project --linked
```

Its `evo_project.json` selects `"archive_blob_save"`. The SDK includes the
four library files once, even when another Archive library is selected. The
build produces `build/BLBAPP.py`, an Archive carrier for the installed EVOP
runner. On launch, the example creates a 1,020-byte value and displays green;
Up replaces it and displays cyan, Down writes a 513-byte value and displays
yellow. From yellow, Up writes an empty value (blue); Up again crosses the
single-chunk boundary with 256 bytes (magenta). Red indicates a read or
integrity error. This is a validation fixture, not a general data editor.

```c
uint8_t value[1020];
int32_t size = evo_save_blob_read("NOTES", value, sizeof(value));
int32_t result = evo_save_blob_write("NOTES", value, 1020);
```

The base name must contain 1–5 uppercase letters. `read` returns the byte
count or a negative `evo_save_result`. Calling it with a null destination and
zero capacity queries the size while validating all chunks and the CRC32. A
short buffer or corrupt value is rejected without changing the destination.
`write` returns `EVO_SAVE_WRITTEN`, `EVO_SAVE_UNCHANGED`, or a negative result.
The accepted length is 0–1,020 bytes, inclusive. Passing a longer value, a
null pointer with a nonzero length, or an invalid base name returns
`EVO_SAVE_INVALID` before an Archive write.

## Format and recovery

Format v1 uses two banks of four 255-byte chunks. The base name gains a bank
letter (`A` or `B`) and a chunk letter (`A`–`D`); the root is named with `M`.
Each item is stored through the guarded `EVS1` 255-byte save API. The 11-byte
root payload is `EVB1`, one bank byte (0 or 1), a little-endian 16-bit length,
and a little-endian CRC32 of the assembled value. Each chunk also has its own
EVS1 CRC32. The public header fixes these v1 sizes and version. An unknown
root version, missing chunk, wrong length, or CRC mismatch returns
`EVO_SAVE_CONFLICT`; a read does not repair or rewrite the value.

An update writes and verifies the inactive bank before publishing the root.
If a chunk write stops before root publication, the previous bank remains
selected; retrying the same value can complete the inactive bank. If root
publication itself fails, inspect the result before trying another write. The
underlying EVS1 two-slot save handles a partially completed root replacement,
but this library has no separate repair command. A shorter update can leave
unused old chunks in its bank; the root length excludes them. This API does
not reclaim those records or provide concurrent access from multiple callbacks.
It is specifically an EVOP App save helper, not a general variable writer.

`python tools/validate_evop_save_blob.py` builds that SDK project and exercises
a 1,020-byte write, cold boot, bank switch, GarbageCollect, OS Reset RAM,
513-byte update, empty and 256-byte boundary updates, an interrupted
inactive-bank chunk, and a changed chunk whose own record checksum remains
valid. It also checks an unknown root version with a valid underlying EVS1
checksum. The emulator accepted the interrupted retry, preserved the old value
until root publication, rejected the corrupt blob and unknown version, and
left signed images unchanged. The project requires an installed runner fixture; running the SDK
build alone does not install the boot hook. No hardware claim follows from
these tests.

## Additional storage controls

- `python tools/validate_evop_blob_name_collision.py` installs a separate user
  Python variable named `BLBMA`, then runs a guest blob write. Read and write
  return `EVO_SAVE_CONFLICT` before the guest changes Archive or signed images;
  the existing user record remains byte-for-byte intact. The OS can change
  Archive during the preceding cold boot, so the write comparison uses the
  post-boot flash snapshot.
- `python tools/validate_evop_blob_initial_resume.py` starts with one complete
  first-bank chunk but no root, modelling an interrupted first save. The guest
  resumes the same value and publishes its root; it reads back after cold
  boot, GarbageCollect, and OS Reset RAM. Pre-existing active Archive payloads
  and signed images remain unchanged. The interrupted chunk is staged by the
  host in a disposable flash copy, so this does not prove every guest flash
  failure point is recoverable.

This banked save is the verified emulator path for small persistent EVOP App
data. Its records are archived Python variables in an `EVS1`/`EVB1` format;
they are not native OS AppVars. The experimental EVOP v2 AppVar create
capability remains disabled.
