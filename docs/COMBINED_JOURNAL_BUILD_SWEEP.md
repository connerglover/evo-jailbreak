# Combined stage build sweep

This is a host build audit for OS 7.1.0.4421, not a calculator package. It
creates a fresh EVJOUR v2 record in a disposable emulator guest, then compiles
all 43 guarded GCFIXC stage-plus-journal variants without running those stages.
Every generated Python program is an **emulator prototype, not deployable on
hardware**. Each sweep directory carries an `EMULATOR_ONLY_DO_NOT_DEPLOY.txt`
notice. Earlier combined payloads lack a pre-stage journal-slot guard, so a
corrupt slot could permit a stage write before refusal. The newer shared
builder checks the current slot before writing, but stages 1–40 still lack a
check of **all prior journal slots**. They remain non-deployable. A full
prefix guard and guest refusal checks are required before treating these as
installer stages.

**The combined terminal variants for stages 41 and 42 are unsafe and must not
be run.** Stage 41 retires the old hook before checking whether its journal
slot is valid; a corrupt slot could strand the installation after retirement.
Stage 42 writes C activation magic before the appended terminal journal slot;
a reset at that boundary would leave activation ahead of durable progress.
The audit emits no transferable `COMB41.py` or `COMB42.py`.

```powershell
python tools/audit_combined_journal_stage_builds.py
```

The current compile-only checkpoint is
`.build/journal-combined-build-sweep-ybnehir7/summary.json`. Its pinned
artifact manifest SHA-256 is
`5da13b7d80308f75ff4cb5a27ff073571cdbe1e44258c13bb0b18b5daae98174`.
It compiled all 43 variants; the largest emitted Python prototype was 13,126
bytes. Only indices 0–40 have Python outputs, all labeled non-deployable.

The transitional build at
`.build/journal-combined-build-sweep-aw22jb24/summary.json` excluded stage 42
but still emitted an unsafe `COMB41.py`; it is historical evidence only.
The earlier build at `.build/journal-combined-build-sweep-9wppyp69/summary.json`
compiled every stage, but emitted both unsafe terminal programs. Prior
`COMB41.py` and `COMB42.py` files under these sweep directories were renamed
`COMB41.UNSAFE-NOT-PY` and `COMB42.UNSAFE-NOT-PY`, with warning files. They
must not be transferred or run. The current audit still compiles both terminal
variants for analysis and records them as `UNSAFE_RETIRE_BEFORE_SLOT_CHECK` and
`UNSAFE_MAGIC_BEFORE_TERMINAL_TOKEN`, with no Python program hashes or sizes.
The audit checks the
source flash and original stage assembly fingerprints, journal binding, unique
slot positions and tokens, exact target geometry, and a 16 KiB program-size
ceiling. It records each generated emulator prototype and compiled payload
SHA-256 separately.

Stages 0–40 share two direct success exits. Retirement stage 41 has one shared
success label and an eight-byte stack local; its combined version restores that
stack before the journal writer. Final magic stage 42 has three success exits.
For these two exceptions, the audit changes only their success exits and
appends the same word-at-a-time journal writer used by the guest-tested stages.
Their refusal branches remain in the original assembly. All 43 variants
compile, but **these sweep variants** of stages 41 and 42 have not been
executed in the guest. Static compilation does not establish safe write order.
This sweep's stage 41 variant lacks a pre-retirement slot check; stage 42 needs
a protocol that durably commits terminal intent before writing activation
magic.

A separate [guarded retirement guest control](COMBINED_JOURNAL_RETIREMENT_GUEST.md)
passed stage 41 with a check of its **own** slot before retirement. That
control host-seeded stages 0–40 and does not yet validate their prior journal
prefix. This sweep keeps its older unguarded stage 41 variant quarantined.

The [two-stage guest control](COMBINED_JOURNAL_TWO_ENTRIES.md) establishes
execution only for stages 0 and 1. Before any complete installer claim, run
the remaining stages with exact persistent flash comparisons, especially the
retirement and final magic transitions, and prove the calculator-side sequence
controller and physical device behavior separately.
