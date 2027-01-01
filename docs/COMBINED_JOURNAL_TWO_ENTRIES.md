# Two consecutive stage and journal entries

This is OS 7.1.0.4421 emulator evidence on disposable flash. It extends the
[single-entry checkpoint](COMBINED_JOURNAL_SINGLE_ENTRY.md) to two guarded data
stages and their EVJOUR v2 progress slots. It is still a host-driven sequence
of two guest Python programs, not a one-click calculator installer.

Run `python tools/validate_combined_journal_two_single_entries_guest.py`.
The latest pinned run is `.build/journal-two-single-entries-ydmkdd88/summary.json`.
The validator guest-creates and finalizes the journal, builds a separate
single-entry native program for each stage, and runs both against the same
evolving `working.flash` file. Each native entry uses the original stage
guard and, on success, commits that stage's eight-byte journal token.

| Program | Native payload | Python source | Result |
| --- | ---: | ---: | --- |
| `COMB0` | 2,960 bytes | 13,156 bytes | `NATIVE 42`, progress 1 |
| `COMB1` | 3,084 bytes | 13,652 bytes | `NATIVE 42`, progress 2 |

Each step requested zero resets and matched the exact expected persistent
flash bytes; the signed image region remained byte-identical. The stage 1
program also passed four disposable interruption controls:

- A written first data word completed the remaining stage and slot.
- A written first slot word completed the second slot word.
- A duplicate run returned `NATIVE 43` without a persistent write.
- A corrupted token returned `NATIVE 45` without a persistent write.

Both programs now check that their journal slot is erased, has only the first
correct token word, or is complete **before** the data-stage write. A corrupt
slot before stage 0 or stage 1 returned `NATIVE 45` with the entire persistent
flash region unchanged. This also prevents a data write that the journal
would later refuse to checkpoint.

Before any stage write, both programs now check the entire journal order:
all earlier slots must match their exact tokens, the current slot must be
erased, resumable, or complete, and all later slots must remain erased.
Stage 0 refused an out-of-order future token. Stage 1 refused missing or
corrupt stage 0 progress and an out-of-order future token. Each refusal
returned `NATIVE 45`, requested zero resets, and left persistent flash
unchanged from its input fixture.

The validator pins all screenshot hashes and checks journal progress after
both main stages and each successful resume. The builder now requires the
entire eight-byte slot to fit below the journal header. Remaining work is to
exercise all stages, package a small on-calculator sequence controller with
safe cleanup, and validate on hardware separately.
