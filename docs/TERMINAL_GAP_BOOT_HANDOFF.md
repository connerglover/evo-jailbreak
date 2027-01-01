# Terminal gap boot handoff: emulator boundary

The saved 43-stage guest run has an interruption window after stage 41 retires
the old `GCFIXC` and before stage 42 writes the new header magic. The archived
`EVJOUR` in that run is **EVJRNL1**, whose final slot is erased. It is a boot
path control, not the newer EVJRNL2 terminal-intent test.

The saved guest flash is an ignored local artifact, not a checked-in fixture.
The command below is reproducible only in a workspace that still has
`.build/journal-full-guest-th09u68z/slot-41.flash` with SHA-256
`017c243af8529808485140363a95c433d0dcca18877d4c9ac6c63c446571157d`.
It cannot run from a fresh checkout without recreating that guest stage run.
Run `PYTHONPATH=tools python tools/validate_terminal_gap_boot_control.py` on
Windows with the OS 7.1.0.4421 emulator CLI built. The validator copies the
guest-produced `slot-41.flash` into a disposable `.build` directory,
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

A [host-seeded distinct `GCFIXE` control](TERMINAL_FALLBACK_SELECTOR.md) now
shows that a strict fallback can supply Home through the no-`GCFIXC` window
and read a journal token without writing flash. Its Archive geometry conflicts
with the current combined-hook target; it is not a guest install or recovery.

## Magic-before-retirement interruption control

`tools/validate_two_active_gcfixc_boot_control.py` requires the same ignored
guest run's `slot-40.flash` (SHA-256
`d7279962d581e9c78545764d640b5b2f651eafdfe65237661c1f59bdc4c1e1cb`)
and `slot-41.flash`. On disposable copies, it **host-seeds only the four new
header magic bytes** into each source. It never installs a writer in the guest.
The resulting `slot-40` copy has two active `GCFIXC` headers; the `slot-41`
copy has only the new active header. This models an interruption between
magic and retirement versus the settled state after both writes.

In the two-active copy, the Archive parser found both active duplicate names.
Cold boot requested two guest resets within 700 million cycles and remained
on the TI loading screen, so the OS directory and Reset RAM menu were not
reachable. In the one-active control, cold boot requested zero resets and
reached an 18-tile Home. Both controls preserved the Archive and signed-image
regions byte for byte after boot. Run
`PYTHONPATH=tools python tools/validate_two_active_gcfixc_boot_control.py`
only when both ignored guest fixtures and the emulator CLI are present.

Writing new magic and then retiring old `GCFIXC` in one native call may reach
the settled state when uninterrupted, but a reset or power loss between the
two flash writes exposes the failed two-active boot state. This order is not
an interruption-safe replacement for an independent boot handoff.
