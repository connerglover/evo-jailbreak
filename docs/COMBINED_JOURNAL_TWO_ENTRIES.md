# Two consecutive stage and journal entries

This is OS 7.1.0.4421 emulator evidence on disposable flash. It extends the
[single-entry checkpoint](COMBINED_JOURNAL_SINGLE_ENTRY.md) to two guarded data
stages and their EVJOUR v2 progress slots. It is still a host-driven sequence
of two guest Python programs, not a one-click calculator installer.

Run `python tools/validate_combined_journal_two_single_entries_guest.py`.
The pinned run is `.build/journal-two-single-entries-cjfcftn_/summary.json`.
The validator guest-creates and finalizes the journal, builds a separate
single-entry native program for each stage, and runs both against the same
evolving `working.flash` file. Each native entry uses the original stage
guard and, on success, commits that stage's eight-byte journal token.

| Program | Native payload | Python source | Result |
| --- | ---: | ---: | --- |
| `COMB0` | 2,824 bytes | 12,612 bytes | `NATIVE 42`, progress 1 |
| `COMB1` | 2,876 bytes | 12,820 bytes | `NATIVE 42`, progress 2 |

Each step requested zero resets and matched the exact expected persistent
flash bytes; the signed image region remained byte-identical. The stage 1
program also passed four disposable interruption controls:

- A written first data word completed the remaining stage and slot.
- A written first slot word completed the second slot word.
- A duplicate run returned `NATIVE 43` without a persistent write.
- A corrupted token returned `NATIVE 45` without a persistent write.

The validator pins all six screenshot hashes and checks journal progress after
both main stages and each successful resume. The builder now requires the
entire eight-byte slot to fit below the journal header. Remaining work is to
exercise all stages, package a small on-calculator sequence controller with
safe cleanup, and validate on hardware separately.
