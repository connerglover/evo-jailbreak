# Bounded updates to an existing RAM list

Include `sdk/evo_ram_list.h` after or instead of `sdk/evo_program.h` to use
`evo_ram_list_replace_small_ints(name, expected, replacement, length)`.
It updates an **existing RAM list** with 1–8 integers from 0 through 999 on
OS 7.1.0.4421. The name must be exactly five uppercase letters. The caller
supplies the values it expects to find; a mismatch refuses without writing.

The replacement must keep zero values in the same positions. The OS encodes
zero with two tokens and nonzero integers with three, so this restriction keeps
the object length fixed. The helper returns the element count after an update,
`0` if the replacement is already present, `EVO_PROGRAM_BAD_ARGUMENT` for an
unsupported request, or `EVO_PROGRAM_UNAVAILABLE` for a missing or different
live object. It rechecks the live body before changing its number tokens.

`python tools/validate_evop_ram_list_replace_general.py` ran two carriers in a
disposable v5 emulator. The guard-only carrier refused a wrong expected value,
a zero-shape change, invalid lengths, and a short name; the original native
USB export was unchanged. The update carrier changed `[0, 99, 100, 255]` to
`[0, 50, 500, 999]`. Its native export matched a stock-created list byte for
byte. `Y=` returned Home, a second launch showed the already-updated state,
and a second `Y=` returned Home. No guest reset or persistent flash change was
observed. Evidence: ignored `.build/evop-list-replace-general-rv8tyltb/`.

A follow-up disposable guest run kept the updated RAM list and its native
export through OS GarbageCollect. The App opened and exited afterward. OS
Reset RAM then removed the RAM list as expected; the App still opened, refused
the missing list without a reset, and returned Home. Signed images and the
active Archive payloads were unchanged across both operations. Evidence:
`.build/evop-list-replace-general-58wvtl26/summary.json`.

This is an emulator-only, in-place list update. It does not create variables,
change list length or zero positions, update archived lists, or support other
OS variable formats. Calculator hardware has not been tested for this
particular helper. The general `write_var` callback remains null.
