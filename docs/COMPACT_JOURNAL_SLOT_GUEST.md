# EVJOUR first-slot guest control

`tools/validate_combined_journal_slot_guest.py` tests a guarded first progress
slot on disposable OS 7.1.0.4421 emulator flash. It copies the guest-created,
OS-visible `EVJOUR` record from the storage trial. The expected output of the
first combined-hook stage is seeded on that copy to isolate the journal writer;
the stage itself is **not** run in this trial. No physical calculator or
emulator source tree is changed.

The generated native writer checks the OS words, walks the Archive header
chain, requires one active `EVJOUR` at its measured address, compares the
record header and every data word outside the slot, and verifies the complete
first-stage target. It then programs the slot's two four-byte words in order,
checking each read-back. A moved record is refused until the caller measures
its new address and builds a new writer.

The full rerun at `.build/journal-slot-guest-hnh0y740/summary.json` observed:

| Trial | Guest line | Persistent flash |
| --- | --- | --- |
| Stop after first word | `JSTEP 50` | Only slot word one changed |
| Resume | `JSTEP 42` | Only slot word two changed |
| Repeat completed writer | `JSTEP 43` | Unchanged |
| Changed immutable digest | `JSTEP 46` | Unchanged |
| Stale record address | `JSTEP 46` | Unchanged |
| First-stage output absent | `JSTEP 48` | Unchanged |
| Commit word before token word | `JSTEP 45` | Unchanged |

The host journal decoder classified the stopped slot as `word-prefix` and the
completed slot as one committed stage with the next slot erased. Every trial
kept signed images unchanged. A cold boot after completion left persistent
flash unchanged, and the OS USB directory still listed the archived journal.
The first-slot token was
`83d8363e8e6dd074`; the full writer Python SHA-256 was
`644577b5825cce2251718c7aac112da089e7177762721ae59b3512d81d00c9e4`.

The writer generator now accepts a selected slot index and checks stage target
bounds by absolute non-overlap with `EVJOUR`. It also has an explicit
single-byte read-back mode for the old-hook retirement stage; the slot itself
still uses only four-byte flash writes. A fresh first-slot rerun after this
change passed the same seven controls at
`.build/journal-slot-guest-rafjw37t/summary.json`. The retirement mode compiled
for the measured one-byte target; its guest execution is part of the later
full-stage trial, not evidence from this first-slot control.

After that trial, the generator gained host-side Archive bounds checks and a
subtraction-based guest bound to refuse addresses that could wrap a 32-bit
addition. `tools/test_combined_journal_slot_bounds.py` rejects malformed and
journal-overlapping targets before compilation. This last bounds change has
host-test evidence only; a matching guest regression has not yet run.

Run `python tools/validate_combined_journal_slot_guest.py` from the repository
root with the ignored pinned fixtures and authorized OS bundle present.

This is a one-slot, synthetic-output emulator control. It does not establish
guest installation of all stages, journal binding after a journal-first
Archive append, automatic controller resume, or calculator hardware behavior.
