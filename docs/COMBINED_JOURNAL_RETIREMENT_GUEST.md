# Combined retirement guard control

OS 7.1.0.4421 emulator evidence only. This is a bounded control, not a
calculator installer. `tools/validate_combined_journal_retirement_guest.py`
guest-creates and finalizes EVJOUR v2, then **host-seeds** GCFIXC stages 0–40
and their journal tokens on a disposable flash copy. Only stage 41 retirement
is guest-executed. This does not establish a 41-stage guest installation.

The initial combined retirement adapter wrote the old hook's status byte
before checking its journal slot. In the disposable bad-slot control, it
printed `NATIVE 45` but had already retired the old hook. That unsafe run is
saved at `.build/journal-combined-retire-8aox3byl/summary.json`; it must not
be used as an installer. The full persistent difference was exactly the old
status byte; the signed region was unchanged and the guest requested no reset.

The guarded variant checks all prior tokens, the stage 41 slot, and the erased
future terminal slot before the old-status branch. It accepts an erased pair,
a correct first token word with erased second word, or the complete token in
the current slot. The passing pinned run is
`.build/journal-combined-retire-t05lpfrl/summary.json`:

| Input | Result | Persistent flash |
| --- | --- | --- |
| Host-seeded progress 41, active old status and erased slot | `NATIVE 42` | Exactly retired status and eight-byte slot token; progress 42 |
| Old status already retired, slot 41 erased | `NATIVE 42` | Exactly completed slot 41 |
| Old status active, first slot word valid | `NATIVE 42` | Exactly retired status and completed second token word |
| Old status active, slot 41 complete | `NATIVE 43` | Exactly retired status; slot unchanged |
| Retired status, first slot word valid | `NATIVE 42` | Exactly completed second token word |
| Status and slot complete | `NATIVE 43` | Unchanged |
| Corrupt slot before retirement | `NATIVE 46` | Entire persistent region unchanged; old hook remains active |
| Earlier token changed | `NATIVE 46` | Entire persistent region unchanged; old hook remains active |
| Future terminal slot occupied | `NATIVE 46` | Entire persistent region unchanged; old hook remains active |

Every control requested zero resets, kept signed images byte-identical, and
has a pinned screen image. The guarded native payload is 2,212 bytes and its
Python carrier is 10,159 bytes. The validator checks complete persistent flash
against exact expected bytes, not only the target addresses.
`NATIVE 43` reports that the slot was already complete; in the active-status
control, retirement still writes the old status byte before that result.
Its output quarantines the unguarded intermediate assembly and native binary
under `UNSAFE_UNGUARDED_INTERMEDIATE` with a `DO_NOT_TRANSFER.txt` warning.
Only the pinned top-level `COMB41.py` is run by this control.

**Do not execute the compiled combined stage 42.** It writes GCFIXC header
magic before EVJOUR terminal intent. A power loss between those writes would
leave active magic without a committed intent token; the journal model rejects
that state. The intended finalization writes the terminal token first, then
lets the already tested authenticated first-Home fallback activate the magic
on the next boot. Stage 42's compile result proves no safe guest execution.

Physical calculator behavior is untested.
