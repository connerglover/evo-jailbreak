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
stock `[44, 55, 66]` list. A second Home launch reaches the EVOP entry at
`0x20173000`. A subsequent `Y=` does **not** reach that entry and the screen
does not return to the first Home image. The trial reports no guest reset or
protected-flash change after the carrier transfer. Evidence is in the
ignored `.build/evop-ram-create-exit-*/summary.json` and screenshots.

The Home image alone does not establish an exited, reusable App. This control
does not solve the lifecycle blocker. The general SDK `write_var` callback
remains null, and there is no GarbageCollect or Reset RAM result for this
creation route.

## Event-frame comparison

The pinned `tools/validate_evop_ram_create_key_path.py` control stops at the
EVOP entry on the later `Y=` key. After an in-place list update, register `r9`
contains the expected `E0C8` token and the App returns Home. After outer
assignment from Up, the later callback instead has stale `E004` in `r9` and
in the event frame at `0x2009A9AC`. The saved interpreter guard word at
`0x2009C950` is `9dd46e96` in both controls; this comparison does not identify
the guard as the cause. `tools/probe_evop_key_context.py` reads these saved
locations without altering flash.

Disassembly of the pinned OS shows that `0x0044C088` calls the inner name
assignment at `0x0044BA50` and then uses interpreter frame routines before it
returns. We have not isolated a supported completion or key-queue restoration
API. A direct write to the event frame, guard word, or scheduler state would
hide the failure rather than establish a safe App lifecycle.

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
delivery. The outer assignment is needed for directory-visible, stock-format
exports but includes this inner call. No OS-owned callback handoff or safe
registration route has been demonstrated. `write_var` stays unavailable;
Reset RAM and GarbageCollect tests of newly created lists would not establish
a usable SDK write while the App cannot reliably exit and relaunch.

Next validation needs a real Home exit, a second launch with working `Y=`,
directory and export preservation, then separate GarbageCollect and Reset RAM
controls. Keep the creation helper opt-in until those pass.
