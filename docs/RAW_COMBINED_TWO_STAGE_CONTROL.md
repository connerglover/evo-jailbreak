# Raw Archive combined-stage control

`python tools/validate_raw_combined_two_stage_guest.py` ran against a disposable
TI-84 Evo OS 7.1.0.4421 emulator flash copy. It did not use calculator hardware.

The host placed two fixed-size `COMBA` and `COMBB` Python Archive records and
an `EVJOUR` record into the fixture. Each carrier contains a real guarded
combined stage and journal-slot Thumb payload. A 1,272-byte native controller
checked the Archive chain, required one active record of each name, verified
the SHA-256 of both complete records, decoded each payload to the previously
tested `0x20173000` scratch slot, and called stages 0 and 1 in order. The
stage payloads were 3,056 and 3,176 bytes; their Archive records were 16,580
bytes each. The resulting flash matched exactly two target writes and two
journal tokens. Journal progress was 2, with zero guest resets and no signed
image change.

The builder's `excluded_installer_payloads` option accepts only the exact
active `COMBA`/`COMBB` data spans. It keeps the default all-payload coverage
when absent. With the option enabled, every Archive header, other payload,
and immutable journal span remains guarded by the stage. The controller's
full-record SHA-256 check covers both omitted carrier bodies before execution.
The fixture uses a fixed-size placeholder pass, a journal-finalization pass,
and a final rebuild after inserting the real carrier bytes; stage assembly and
journal binding remain identical across passes.

Both same-size carrier mutations were refused before any persistent write.
A corrupt first journal slot was also refused without a write. An active
duplicate carrier was refused by the emulator's USB receive path with `BZ`
before the native scanner could execute; the scanner's duplicate branch has
not yet been exercised in a guest. This trial is a bounded two-stage control,
not a one-click installer or hardware validation.

Evidence: `.build/raw-combined-two-stage-y5rd22d2/summary.json` is the local
ignored trial output. The validator pins the observed screenshots and exact
flash deltas for repeat runs.
