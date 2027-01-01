# Single-entry stage and journal control

OS 7.1.0.4421 emulator evidence only. This is a bounded installation control,
not a calculator release or a complete one-click installer.

`python tools/validate_combined_journal_single_entry_guest.py` starts with a
guest-created, finalized EVJOUR v2 record on disposable flash. It builds the
same guarded first GCFIXC data-stage assembly used by the staged installer,
then changes only its two successful return sites to continue into a short
journal writer. The stage still checks the OS, the prior Archive headers, and
the journal's immutable data. After verifying the exact 256-byte stage data,
the continuation checks the two mutable slot words and writes them one word
at a time with readback. One native `entry()` call executes both steps.

The latest passing pinned rerun is `.build/journal-single-entry-frl9n812/summary.json`. Its
2,960-byte native payload generated a 13,170-byte Python program. The emulator
showed `NATIVE 42`, requested zero resets, and changed exactly the expected
first data stage and eight-byte journal token within persistent flash. Signed
images were byte-identical to the stock source.

The same program also passed separate disposable controls:

| Input | Result | Persistent flash |
| --- | --- | --- |
| First stage word written, remainder erased | `NATIVE 42` | Completed stage and slot only |
| First journal word written, second erased | `NATIVE 42` | Completed second word only |
| Stage and slot already complete | `NATIVE 43` | Unchanged |
| Wrong first token word | `NATIVE 45` | Unchanged |

The continuation's token-state guard also runs before the stage's first flash
write, so a damaged slot cannot authorize a data write. The two-stage control
tests that refusal before stages 0 and 1.
The current builder also checks the full journal order before writing: exact
earlier tokens and erased later slots. The two-stage control tests missing,
corrupt, and out-of-order slots with no persistent write.

The validator pins each screen image and compares the full persistent flash
slice, not just the target bytes. It confirms zero resets and unchanged signed
images in every control. The earlier inline two-payload Python controller
reset before writing Archive; this shorter single-entry payload avoids that
observed failure in this one-stage emulator trial.

Remaining work: generate the combined entry for every stage, prove each
journal transition and interruption boundary, then provide a small
calculator-side sequence controller that can resume after Reset RAM. No
physical TI-84 Evo was used for this test.
