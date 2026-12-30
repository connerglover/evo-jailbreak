# Typed RAM variable reads

`evo_ram_read_typed()` is a bounded, read-only EVOP helper for OS 7.1.0.4421.
It reads two live RAM variable formats through the OS object table:

| Type | Type ID | Returned bytes |
| --- | ---: | --- |
| Python script | `EVO_RAM_VAR_PYTHON` (15) | Source text, without the OS object header |
| List | `EVO_RAM_VAR_LIST` (1) | Little-endian expression tokens, including the `E5` and `D9` delimiters |

Pass a null destination and zero capacity to query the byte length. The
maximum is 8,192 bytes. A list destination must be halfword aligned. A short
or unaligned buffer returns `EVO_PROGRAM_BAD_ARGUMENT` without copying.
Missing or archived variables return `EVO_PROGRAM_UNAVAILABLE`. The caller
must specify a type; names are interpreted by the OS's type-specific rules.
This is a typed slice of a future RAM-variable service, not a decoder for
arbitrary OS types. The runner's `read_var` and `write_var` callbacks remain
null.

`python tools/validate_evop_ram_typed.py` ran a linked program in a disposable
v5 emulator fixture. A RAM `LOADMOD` script produced a green screen, and a RAM
`EVLST` list produced a blue screen. The program checked content, byte lengths,
unknown type, short buffer, and unaligned list buffer. There were no guest
resets or signed-image changes. The validator pins both the fixture SHA-256
and the relocated runner bytes, so an older execution-slot fixture is refused.
Evidence: ignored `.build/evop-ram-typed-65zfifdp/`. This has not run on
hardware.

The attempted OS list-assignment call at `0x0044ba50` reset a disposable
emulator guest before returning. A paired, pinned diagnostic now compares
the same entry from stock Python `store_list` and from the old-slot EVOP App
(`tools/validate_evop_ram_write_context.py`,
`.build/evop-ram-write-context-nze81gkx/`). Stock arrived from
`LR=0x0044c0ef`, created the live list, and returned without a reset. EVOP
arrived from `LR=0x2017016b`, then entered a SecureFault at
`PC=0x00100e60`, `SFAR=0x2345545a`, and reset. Both trials left Archive and
signed images unchanged. The OS overwrites `r2` with zero immediately at
entry, so the differing incoming third argument alone does not explain the
failure. The caller or object lifecycle difference is unresolved. A safe OS
task handoff and lifecycle controls are needed before exposing `write_var`;
this diagnostic is not a calculator-side writer.

The first divergent OS branch is now identified. At `0x0038ce58`, stock
Python's source slot is an anonymous list body and classifies as `r9=6`.
The first EVOP trial passed the named list's metadata slot instead and
classified as `r9=99`, taking the error path. A guarded second EVOP trial
passed the adjacent body slot (`metadata slot - 4`) only when the source list
was live and the target name was absent. It classified as `6`, returned with
zero resets, and left an `EVSAV` list-shaped object in the live table beside
`EVLST`. The OS USB directory still listed only `EVLST`; it did not expose
`EVSAV`. The App's immediate result screen was red. With no source list, the
guard never reached the OS routine and made no flash change. Evidence:
`tools/probe_evop_ram_list_assign_slot.py`,
`.build/evop-list-slot-60se3x9a/`. This partial table mutation is rejected
as a RAM-variable write. A complete path needs an OS-owned temporary object
and confirmation through the OS directory and normal variable lifecycle.

## Existing small RAM lists

`evo_ram_list_replace3_small()` is an experimental, narrow write helper for an
**existing RAM list** of exactly three one-token integers from 0 through 99.
It takes expected and replacement values in normal list order, verifies the
live OS object, its 11-token body, and every expected token before changing
the three number tokens in place. It returns `3` on replacement, or refuses a
missing, different, or malformed list without writing. It neither allocates a
list nor changes the OS directory. It is specific to OS 7.1.0.4421, and the
runner's general `write_var` callback remains null.

`python tools/validate_evop_ram_list_inplace.py` ran in a disposable pinned v5
emulator. It refused an out-of-range value, a missing list, and a list
containing `[11, 22, 34]`, and
recognized an already updated list without writing again. It updated an OS
created RAM `EVLST` from `[11, 22, 33]` to `[44, 55, 66]`. After the App exited,
the OS directory still listed one `EVLST`; its native USB export matched the
bytes of a stock OS created `[44, 55, 66]` list. The guest did not reset, and
Archive and signed images did not change. The validator pins the flash and
relocated runner hashes. Evidence: ignored `.build/evop-ram-inplace-nkog23hs/`.
The pinned `tools/validate_evop_ram_create_key_path.py` control also reached
the EVOP exit callback after this in-place update and matched the Home screen.
The same key stimulus did not reach that callback after an OS outer-assignment
list creation on launch. When creation ran from an Up callback, a later `Y=`
reached EVOP with a stale Up token and still did not return Home. The two write
paths have different demonstrated lifecycles.
No hardware test has been done. A separate [emulator trial](EVOP_RAM_CREATE.md)
now establishes a bounded OS-owned list creation path. Creating the list on
an Up callback and exiting in that same callback preserved later App key
handling, native export, GarbageCollect, and recreation after Reset RAM in the
disposable emulator. This result covers small integer lists only. The general
`write_var` callback remains null.
