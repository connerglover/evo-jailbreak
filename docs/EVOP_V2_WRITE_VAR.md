# EVOP v2 RAM write prototype

`sdk/evo_program_v2.h` defines an opt-in ABI extension. Its first 32 bytes are
the unchanged v1 callback table. A guest must check the table size, version,
capability bit, and callback pointer before using `evo_write_typed_v2`. Existing
v1 carriers continue to use the v1 table. The v1 `write_var` slot stays null.
The generic v2 helper now checks the capability for the requested operation:
List replacement requires `EVO_V2_CAP_LIST_REPLACE1`, while the experimental
AppVar byte update requires `EVO_V2_CAP_APPVAR_BYTE200`. An absent capability
returns `EVO_PROGRAM_UNAVAILABLE` without calling the runner callback; an
unknown operation returns `EVO_PROGRAM_BAD_ARGUMENT`.

The emulator prototype implements one operation: replace the sole integer in
an existing five-letter RAM List. The guest passes two native-endian 16-bit
integers, expected and replacement. The callback compares the current value
and updates one aligned 16-bit token. It returns 1 for a change, 0 if the
replacement is already present, or a negative error. It rejects wrong type,
operation, byte count, nonuppercase name, values outside 0–999, a change in
the zero/nonzero token shape, an Archive name collision, and an unexpected
current value. It does not create a list or modify an AppVar. An existing
helper creates the test list, so creation is outside this v2 service.

Run `python tools/validate_evop_v2_write_var.py` to build a disposable 12 KiB
Archive record and guest program. The test requires the local emulator CLI,
the bundled OS 7.1.0.4421 image, ARM compiler, and sender. It checks native
USB exports at value 42 before and after a separate Down-key refusal phase,
then at value 99 after the permitted update on `Y=`. The refusal phase checks
wrong expected value, type, size, token shape, Archive name collision, name
case, operation, and cross-capability dispatch using a sentinel callback. The
unchanged native export proves these refusals did not
partially alter the RAM list. The validator then checks the list after
GarbageCollect, confirms Reset RAM removes it,
reopens the archived guest, compares active Archive payloads and signed images,
and runs the existing v1 Color Toggle carrier on the same v2 runner.

This is an emulator fixture, not a calculator transfer package. The current
record size, runner RAM placement, and callback addresses are generated for
that fixture. A production write service still needs a bounded general
create/update path for List and AppVar, duplicate/name collision rules across
RAM and Archive, power-loss recovery for multiword changes, installed-package
layout validation, and physical lifecycle testing. The single aligned token
write in this prototype is logically atomic in the emulator; it is not a
power-loss guarantee for calculator hardware.
