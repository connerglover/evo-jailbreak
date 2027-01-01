# Combined stage build sweep

This is a host build audit for OS 7.1.0.4421, not a calculator package. It
creates a fresh EVJOUR v2 record in a disposable emulator guest, then compiles
all 43 guarded GCFIXC stage-plus-journal programs without running those stages.

```powershell
python tools/audit_combined_journal_stage_builds.py
```

The pinned rerun at `.build/journal-combined-build-sweep-9wppyp69/summary.json`
compiled every stage. Generated Python programs ranged from 7,750 to 12,774
bytes. The deterministic artifact manifest SHA-256 was
`b5bf19e43529b79efe9da3bfe73a802429ce599985922a0d8be8749855dafef0`;
a separate first build produced the same 43 stage rows. The audit checks the
source flash and original stage assembly fingerprints, journal binding, unique
slot positions and tokens, exact target geometry, and a 16 KiB program-size
ceiling. It records each generated program and payload SHA-256.

Stages 0–40 share two direct success exits. Retirement stage 41 has one shared
success label and an eight-byte stack local; its combined version restores that
stack before the journal writer. Final magic stage 42 has three success exits.
For these two exceptions, the audit changes only their success exits and
appends the same word-at-a-time journal writer used by the guest-tested stages.
Their refusal branches remain in the original assembly. All 43 variants
compile, but stage 41 and 42 **have not been executed in the guest**.

The [two-stage guest control](COMBINED_JOURNAL_TWO_ENTRIES.md) establishes
execution only for stages 0 and 1. Before any complete installer claim, run
the remaining stages with exact persistent flash comparisons, especially the
retirement and final magic transitions, and prove the calculator-side sequence
controller and physical device behavior separately.
