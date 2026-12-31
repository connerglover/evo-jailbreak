# Terminal gap boot handoff: emulator boundary

The saved 43-stage guest run has an interruption window after stage 41 retires
the old `GCFIXC` and before stage 42 writes the new header magic. The archived
`EVJOUR` in that run is **EVJRNL1**, whose final slot is erased. It is a boot
path control, not the newer EVJRNL2 terminal-intent test.

Run `PYTHONPATH=tools python tools/validate_terminal_gap_boot_control.py` on
Windows with the OS 7.1.0.4421 emulator CLI built. The validator copies the
pinned guest-produced `slot-41.flash` into a disposable `.build` directory,
cold-boots it, uses the OS Reset RAM menu, and checks the Archive and signed
image ranges after every step. It does not write a candidate hook.

Observed on that exact flash:

- Cold boot reached the stock 12-tile Home with no guest reset. The old
  `GCFIXC` was retired, the new `GCFIXC` magic stayed erased, and `GCFIXD`
  remained active.
- Reset RAM reached the cleared screen and then the same Home after one
  guest reset. No `GCFIXC` activation occurred. Archive and signed image
  bytes stayed identical to the guest-produced source.

The active 12 KiB `GCFIXD` data hash is
`752b7af2d02d7df4ba60b04070634c92f6da36ec543b14cc8cff65e143e8e3ec`.
It is the earlier resident payload, not the later dual-runner payload with a
GD00 decoder and dispatcher. The latter differs in 731 byte positions that
would require programming a flash bit from zero to one, so it cannot replace
this active record in place. The combined `GCFIXC` boot payload is unavailable
while its old status is retired and its new header is incomplete. Its EVCOMP
helper is therefore unavailable in this interval too.

## Required prototype boundary

A calculator-only recovery prototype must establish an independent boot path
**before** retiring old `GCFIXC`. A viable experiment would append a distinct
resident record through guarded guest stages, prove the OS selects it in the
no-`GCFIXC` window, and have its first-Home callback validate a single active
EVJRNL2 record, its immutable binding, all 42 prior stage targets, the complete
terminal-intent token, the retired old status, staged new data and header tail,
and erased new magic. Only then may it write the four magic bytes. It must
refuse missing, corrupt, duplicated, or relocated records. The stage manifest
and journal binding must be rebuilt around the added resident record and
verified before the old hook is retired. The host-side controller cannot stand
in for this guest boot path.

No such guest-installed independent resident exists in the current pinned
journal package. A host-seeded callback or a Python transfer after reboot would
not establish autonomous recovery.
