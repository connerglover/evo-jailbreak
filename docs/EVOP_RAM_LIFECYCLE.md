# RAM list creation and App lifecycle

Scope: disposable TI-84 Evo emulator with OS 7.1.0.4421. This is not a
calculator-side installation procedure.

## Same-callback exit control

`python tools/validate_evop_ram_create_exit.py` builds an EVOP carrier from the
bounded three-integer list probe. The program creates `EVSAV` through the OS
outer assignment on an Up callback, then returns `EVO_PROGRAM_EXIT` from that
same callback. The probe uses a pinned flash fixture and writes only a fresh
emulator copy.

The first screen after creation matches the known Home PNG SHA-256
`a9e46fe62a7024878c4efe26ccd08f247e0ab0c06e2983e6d41504fce91b8e44`.
The OS directory contains one `EVSAV`, and its native USB export matches the
stock `[44, 55, 66]` list. An **unbroken** second Home launch followed by Up
draws the idempotent blue screen. A later `Y=` reaches the EVOP callback with
token `E0C8` in an independent breakpoint branch; the unbroken branch returns
to the exact Home image. The OS directory still contains one `EVSAV` and its
native export still matches stock. The trial reports no guest reset or
protected-flash change after the carrier transfer. Evidence is in the ignored
`.build/evop-ram-create-exit-*/summary.json` and screenshots.

An earlier version of this validator stopped at EVOP entry on relaunch, saved
the breakpoint state, and continued from it. That debugger continuation lost
later key delivery, so it was an invalid App lifecycle test. The direct
sequence and the independent key-token branch remove that confounder. This is
still a bounded helper on one pinned OS version, not a general writer API.

## Event-frame comparison

The pinned `tools/validate_evop_ram_create_key_path.py` control stops at the
EVOP entry on the later `Y=` key. After an in-place list update, register `r9`
contains the expected `E0C8` token and the App returns Home. After outer
assignment from Up **with `EVO_PROGRAM_CONTINUE`**, the later callback instead
has stale `E004` in `r9` and
in the event frame at `0x2009A9AC`. The saved interpreter guard word at
`0x2009C950` is `9dd46e96` in both controls; this comparison does not identify
the guard as the cause. `tools/probe_evop_key_context.py` reads these saved
locations without altering flash.

Disassembly of the pinned OS shows that `0x0044C088` calls the inner name
assignment at `0x0044BA50` and then uses interpreter frame routines before it
returns. A direct write to the event frame, guard word, or scheduler state is
not part of the working route. Returning `EVO_PROGRAM_EXIT` in the same
callback as successful creation lets the OS own the handoff; returning
`EVO_PROGRAM_CONTINUE` leaves the later Up event stale in the tested case.

## Assignment boundary control

`python tools/validate_evop_ram_allocate_key_path.py` builds a carrier that
calls OS allocator `0x00451020`, fills an owned temporary list body, and skips
name assignment. In the pinned disposable emulator, a later `Y=` reached the
EVOP callback with token `E0C8` and returned to the known Home image. It did
not reset or change protected flash. Evidence:
`.build/evop-ram-allocate-key-ofanc4rb/summary.json`.

`python tools/validate_evop_ram_create_inner.py` makes the same temporary
object and calls only the inner name assignment at `0x0044BA50`. It created
the `EVSAV` live-table object without a guest reset, but the OS USB directory
did not list `EVSAV`. The pinned key-path control also found that a later
`Y=` did not reach EVOP entry. Evidence:
`.build/evop-ram-create-inner-w6lsfn20/summary.json` and
`.build/evop-ram-key-path-4v0g6wh3/summary.json`.

The inner call is the first tested operation that breaks subsequent App key
delivery **when the callback continues**. The outer assignment is needed for
directory-visible, stock-format exports but includes this inner call. The
same-callback exit control above establishes one usable lifecycle for the
bounded list helper. It does not establish that other App state or OS object
types can safely continue after assignment. The general `write_var` callback
stays null.

`python tools/validate_evop_ram_create_gc_reset.py` continues the passing
same-callback exit trial through one guest Catalog GarbageCollect and OS Reset
RAM on a disposable flash copy. GarbageCollect preserves active Archive
payloads and signed images. In the same RAM session, `EVSAV` still exports as
the stock list and the App opens, draws its idempotent blue screen, and exits
Home. Reset RAM removes the temporary list as expected; the App then recreates
it on Up, exits Home, relaunches, draws blue, exits Home again, and exports the
stock bytes. This is emulator evidence only. Hardware behavior remains
untested, and broader SDK write formats remain unavailable.
