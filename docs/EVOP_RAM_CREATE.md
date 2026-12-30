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

Static inspection of the stock path found `0x004543d0` calling allocator
`0x00451020` and initializer `0x003c2fc0` before the temporary list-body
slot appears in the OS manager at `0x00387644`. Their calling and ownership
contracts are not yet established. The exact post-assignment registration
subroutine inside `0x0044c088` is also not isolated. Those are the next
requirements for a general RAM writer.
