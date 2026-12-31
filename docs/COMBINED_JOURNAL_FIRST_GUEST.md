# Journal-first combined hook: emulator checkpoint

`tools/validate_combined_journal_first_guest.py` joins the guest Archive writer
and the 43 guarded combined GCFIXC stages on one disposable OS 7.1.0.4421
flash copy. It does not use a physical USB port.

The journal has to be placed **before** the hook stages: adding its 1,064-byte
Archive record moves the free header and all later hook targets. Its digest
also binds the final stage geometry. The trial therefore used two passes:

1. Guest-write an OS-visible `EVJOUR` with erased digest, CRC, and commit slots.
2. Measure the actual post-transfer Archive chain. The stage builder guards
   every other record's full payload, the journal header, and three fixed
   envelope spans. It excludes only the journal's digest, CRC, and used slots.
3. Build the stage manifest and compute its journal digest. Guest-program the
   digest and CRC into the erased journal window with a guarded native stage.
4. Rebuild from the finalized flash. Require the same binding digest, target
   geometry, and stage executable hashes before starting the hook stages.
5. Transfer one stage at a time to RAM. Check its executable hash, authenticate
   the complete journal, then require an exact single-span persistent write.

The builder's mutable-record exception requires exactly one active type-17,
1,064-byte wrapped `EVJOUR` at the measured address. Missing fixed spans,
extra spans that cross mutable windows, wrong address, and wrong type fail
`tools/test_combined_journal_layout.py`. A changed journal digest fails the
controller's journal model before stage execution.

The pinned run at `.build/journal-first-install-wahdqwgc/summary.json`
guest-finalized `EVJOUR` at `0x00fa9e40` and installed all 43 stages. The
two-pass binding stayed
`d0c8f9ece09954963785d17f6a4d4e4e3b3b8553280a15d10ba5278ad4c908b2`.
Every stage changed only its intended bytes; journal and signed-image bytes
stayed unchanged through the stage sequence.

`tools/validate_combined_journal_first_postflight_guest.py` copied that completed
flash and passed cold Home state, distinct and stable selected/idle EvoColor
art, OS GarbageCollect, post-GC Home and Apps list. GC relocated `EVJOUR`
byte-identically and preserved the active Archive payloads and signed bytes.
Evidence is in `.build/journal-first-install-wahdqwgc/postflight/summary.json`.

The host drove these stages. It did **not** write the journal's progress slots
or resume after an interrupted install. A separate guarded guest slot writer
and a full resume controller are required before calling this a one-click
installer. GarbageCollect during a partial static-address install must stop
the controller and trigger a new measured plan. No calculator hardware was
used for this trial.
