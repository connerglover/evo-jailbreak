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
yellow. Red indicates a read or integrity error. This is a validation fixture,
not a general data editor.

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

Each blob has two banks of four 255-byte chunks. The root record stores the
selected bank, length, and CRC32. Updating a value writes and verifies the
inactive bank, then publishes the root. A stopped chunk write leaves the
previous bank selected. A shorter update can leave unused old chunks in its
bank; the root length excludes them. The API does not yet reclaim those unused
records or provide concurrent access from multiple callbacks.

`python tools/validate_evop_save_blob.py` builds that SDK project and exercises
a 1,020-byte write, cold boot, bank switch, GarbageCollect, OS Reset RAM,
513-byte update, an interrupted
inactive-bank chunk, and a changed chunk whose own record checksum remains
valid. The emulator accepted the interrupted retry, preserved the old value
until root publication, rejected the corrupt blob, and left signed images
unchanged. The project requires an installed runner fixture; running the SDK
build alone does not install the boot hook. No hardware claim follows from
these tests.
