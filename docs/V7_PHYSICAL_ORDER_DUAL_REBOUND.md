# Physical-order dual hook rebind

The saved post-GD14 guest image has 13 user Archive records, an active 4 KiB
`GCFIXB`, and 3,840 bytes already programmed in the original `GCFIXD`
target. The source builder completes the remaining original `GCFIXD` bytes
in a **host-constructed disposable fixture**. This models a possible later
state; it does not finish installation on the calculator.

The rebound successor is `GCFIXE`. Its 12 KiB data starts at `0x00fba8bc`
and its header is at `0x00fbd8bc`, after the completed original `GCFIXD`.
The entire successor span is checked for erased bytes. The original
`GCFIXD` remains active so GarbageCollect retains GD00–GD14.

`tools/validate_v7_physical_dual_rebound.py` compiles a new stack stub that
finds `GCFIXE`, binds the first-Home GD00 decoder to the new Archive carrier
and target, and compiles the grouped follow-up runner and EVSA–EVSD modules
against the new resident prefix. The GCFIXC boot hook retires `GCFIXE` by
exact name and prefix after activation, leaving the original `GCFIXD`
active. It also adds an all-module EVSA preflight: damaged later modules
must stop before the first GCFIXC write.

The rebound build uses 2,720 bytes for the follow-up runner, 800 bytes for
the GD00 decoder, and 40 bytes for the dispatcher. The calculated GD00
carrier is 2,621 bytes and its guarded target is `0x00fb6df8`. The
GCFIXE prefix FNV is `0x1bf73b83`; the data SHA-256 is
`ccc0bdff393b6e57fdc3ab71234d0f7bb42a7f55d853de23c1cf6dcc6de8d4f6`.

The guest installer, callback, GarbageCollect, Apps list, and Reset RAM
results will be recorded here after the emulator runs finish. The current
hardware package and calculator Archive have not been changed by this work.
