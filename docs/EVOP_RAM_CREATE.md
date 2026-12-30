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
routine. A second callback or launch sees the completed target and does not
call assignment again.

The emulator trial showed:

| Control | Result |
| --- | --- |
| Missing `EVLST` | Refused before the OS assignment call; no reset |
| Python script named `EVLST` | Refused before the OS assignment call; no reset |
| List with unexpected `[11, 22, 34]` contents | Refused before the OS assignment call; no reset |
| List source | OS classifier `r9=6`; no reset |
| App exit | One `EVSAV` entry in the OS USB directory |
| Native USB export | `EVSAV` data matches stock-created `[11, 22, 33]` bytes; type 1, RAM flags 0 |
| Repeated launch | No second assignment call; one `EVSAV` entry remains |
| Persistent data | Archive and signed image bytes unchanged after the carrier transfer |

Evidence: ignored `.build/evop-list-outer-93ot3rq_/`. No calculator was
accessed for this test. The SDK's general `write_var` callback remains null.
The trial clones an existing fixed-size list; it does not create an OS-owned
temporary object from arbitrary data or create Python source variables.

## Creating values without a source list

An intermediate emulator control combined the OS clone route with the
checked SDK list update. `tools/validate_evop_ram_create_values.py` cloned
`[11, 22, 33]` into a new `EVSAV` and changed only its three tokens to
`[44, 55, 66]`. After App exit, the target's native export matched a stock
`[44, 55, 66]` list while the source export stayed unchanged. Missing,
wrong-type, and unexpected-content sources were refused; a repeat launch
left one target. Evidence: `.build/evop-ram-create-values-6eg05gp_/`.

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

The final trial classified the new temporary body as a list (`r9=6`), did not
reset, and returned from the App to Home. The OS directory listed exactly one
new `EVSAV` RAM list, and its native USB export matched a stock-created
`[44, 55, 66]` list byte for byte. A Python variable already named `EVSAV`
was refused before the outer assignment call. A second App launch did not
assign again and left exactly one target in the directory. Archive and signed
image bytes did not change. Evidence: `.build/evop-temp-create-fsxp8hcp/`.

This establishes **bounded three-integer list creation in the emulator**. The
general SDK `write_var` service still needs controls for other list shapes,
names, OS object types, target collisions, and hardware behavior. The exact
post-assignment registration subroutine within `0x0044c088` is not isolated.
The public `write_var` callback remains null.
