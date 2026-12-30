# Creating a RAM list from an existing list

The stock OS 7.1.0.4421 `store_list` path calls an outer assignment routine at
`0x0044c088`. It validates the source expression, calls the inner naming
routine at `0x0044ba50`, and performs further completion steps. Calling only
the inner routine produced an `EVSAV` list-shaped live-table entry that the OS
USB directory did not show. The outer call is necessary in the observed case.

`tools/probe_evop_ram_list_outer.py` tests this on a **disposable v5 emulator**.
It pins the flash image, relocated runner bytes, and source list SHA-256. The
App first checks that `EVLST` is a live RAM list with the exact 11-token body
for `[11, 22, 33]`, that its body slot is in the OS table, and that `EVSAV` is
absent. It passes the `EVLST` body slot and encoded `EVSAV` name to the outer
routine. The callback checks for an existing identical target, but a true
second App launch has not been demonstrated.

The emulator trial showed:

| Control | Result |
| --- | --- |
| Missing `EVLST` | Refused before the OS assignment call; no reset |
| Python script named `EVLST` | Refused before the OS assignment call; no reset |
| List with unexpected `[11, 22, 34]` contents | Refused before the OS assignment call; no reset |
| List source | OS classifier `r9=6`; no reset |
| OS USB directory query | One `EVSAV` entry while the App is still active |
| Native USB export | `EVSAV` data matches stock-created `[11, 22, 33]` bytes; type 1, RAM flags 0 |
| Later key stimulus | No second assignment call; one `EVSAV` entry remains, but App relaunch was not established |
| Persistent data | Archive and signed image bytes unchanged after the carrier transfer |

Evidence: ignored `.build/evop-list-outer-93ot3rq_/`. No calculator was
accessed for this test. The SDK's general `write_var` callback remains null.
The trial clones an existing fixed-size list; it does not create an OS-owned
temporary object from arbitrary data or create Python source variables.
The pinned key-path control `tools/validate_evop_ram_create_key_path.py` shows
that `Y=` did not reach the EVOP callback after an outer assignment on launch,
whereas it did after an in-place list update. Moving creation to an Up-key
callback allowed a later callback, but that callback still received the stale
Up token `E004` rather than `Y=` token `E0C8`; Home was not reached. App exit
and relaunch therefore remain unproven for this route.

## Creating values without a source list

An intermediate emulator control combined the OS clone route with the
checked SDK list update. `tools/validate_evop_ram_create_values.py` cloned
`[11, 22, 33]` into a new `EVSAV` and changed only its three tokens to
`[44, 55, 66]`. The target's native export matched a stock
`[44, 55, 66]` list while the source export stayed unchanged. Missing,
wrong-type, and unexpected-content sources were refused; a later directory
query still showed one target. Evidence: `.build/evop-ram-create-values-6eg05gp_/`.

`tools/trace_stock_ram_list_allocator.py` pins the stock Python sequence. It
enters `0x00451020` with kind `1` and an initial allocation size of four
bytes. The allocator returns managed slot `0x2017d110`; the stock initializer
at `0x003c2fc0` receives that same slot, and the later name assignment at
`0x0044ba50` receives it again. The stock interpreter grows and fills that
temporary object between the calls. Evidence:
`.build/stock-ram-allocator-tzy7it8y/`.

`tools/probe_evop_ram_temp_create.py` tests a bounded direct construction in
a disposable v5 emulator. It calls the OS allocator with kind `1` and 35
bytes, validates the returned managed slot and body address, zeroes all 35
bytes, writes the three-element list header and expression tokens for
`[44, 55, 66]`, then calls the outer assignment routine. A 30-byte allocation
left an uninitialized byte in the native export, so the full zeroed size is
required for this stock-compatible record.

The final trial classified the new temporary body as a list (`r9=6`) and did
not reset. The OS directory listed exactly one
new `EVSAV` RAM list, and its native USB export matched a stock-created
`[44, 55, 66]` list byte for byte. A Python variable already named `EVSAV`
was refused before the outer assignment call. A later key stimulus did not
assign again and left exactly one target in the directory. It did not prove
a second App launch. Archive and signed
image bytes did not change. A wrong-size target list was also refused.
Evidence: `.build/evop-temp-create-x84hrbln/`.

This establishes **bounded three-integer list creation in the emulator**. The
general SDK `write_var` service still needs controls for other list shapes,
names, OS object types, target collisions, and hardware behavior. The exact
post-assignment registration subroutine within `0x0044c088` is not isolated.
The public `write_var` callback remains null.

## Opt-in SDK helper

`evo_ram_create_list3_small(name, values)` exposes the bounded path in
`sdk/evo_program.h`. `name` must contain exactly five uppercase letters;
`values` must contain three integers from 0 through 99. It returns `3` when
it creates a RAM list, `0` when an identical list already exists,
`EVO_PROGRAM_BAD_ARGUMENT` for unsupported input, and
`EVO_PROGRAM_UNAVAILABLE` for a target collision or unexpected OS layout.
It validates the pinned OS instructions, live object table, allocated slot,
and full list body before calling the OS assignment routine. A Python target
with the same name or a list with another size is refused before assignment.

`python tools/validate_evop_ram_create_sdk.py` compiled the helper into an
EVOP carrier and ran it in a disposable v5 emulator. It created `EVSAV` with
`[44, 55, 66]` and `EVNEW` with `[1, 2, 3]`. Both appeared
exactly once in the OS directory and each native export matched a stock
created list while the App was still active. A later key stimulus did not
call assignment again; a true second launch has not been shown. Invalid names
and values, Python target collision, and a target
list with the wrong size were refused. There were no guest resets or
persistent flash changes after the carrier transfer. Evidence:
`.build/evop-ram-create-sdk-4uj873n0/`.
This is **emulator evidence only**; hardware behavior and other RAM variable
formats are untested. The general `write_var` callback remains null.

## Bounded variable-length integer lists

`evo_ram_create_small_int_list(name, values, length)` extends the opt-in
helper to 1–8 elements with integer values from 0 through 999. It still
requires a five-letter uppercase name. The stock OS expression stream starts
with `E5`, stores the elements in reverse order, and ends with `D9`. Each
nonzero integer has `value, 1, 1F` tokens; zero uses `0, 1F`. The header
records element and token counts. The managed allocation also includes the
zero trailer bytes observed in native list exports.

`python tools/validate_evop_ram_create_general.py` compared native USB exports
against stock-created lists in a disposable v5 emulator. The cases were one,
two, four, and eight elements, including zero, 100, 255, and 999. All five
targets appeared exactly once in the OS directory and matched the stock
export bytes. Invalid lengths and values, a Python-name collision, and a
wrong-size list target were refused. There was no guest reset or protected
flash change in the run. Evidence: ignored
`.build/evop-ram-create-general-73k3z9v9/`.

These original checks occurred while the App remained active. Assigning on
launch and returning `CONTINUE` disrupted later key delivery in the pinned
key-path test. That sequence is not a usable write pattern.

## Exiting after creation

`python tools/validate_evop_ram_list_unbroken.py` independently compiled an
EVOP carrier using `evo_ram_create_small_int_list()` to create RAM list
`EVVAL` with `[7, 8]`. It called the helper on an Up callback and returned
`EVO_PROGRAM_EXIT` in that same callback when creation succeeded. This trial
used **no emulator breakpoints**. The first exit reached Home; a second launch
received Up, found the identical list, and exited with `Y=`. The OS directory
listed one `EVVAL`, and its native USB export matched the stock two-element
list byte for byte.

Guest GarbageCollect completed. The list remained directory-visible with the
same export, and the App launched, received Up, and exited normally afterward.
The OS Reset RAM command then removed the RAM list, as expected. The App
remained installed and recreated the same list on the next launch. Signed
images and active Archive payload hashes were preserved. Evidence: ignored
`.build/evop-ram-unbroken-3_ubhppw/summary.json`. These results are from a
disposable OS 7.1.0.4421 emulator only. Other variable formats and calculator
hardware remain untested; the general `write_var` callback remains null.
