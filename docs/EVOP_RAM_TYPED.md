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
