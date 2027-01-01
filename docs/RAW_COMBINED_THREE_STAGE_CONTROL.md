# Three raw Archive stages in the emulator

Run `python tools/validate_raw_combined_three_stage_guest.py` from this repo.
The validator uses a disposable TI-84 Evo OS 7.1.0.4421 emulator flash copy.
It does not touch calculator hardware.

The host seeds fixed-size `COMBA`, `COMBB`, and `COMBC` Python Archive records
and `EVJOUR`. Each carrier contains one real combined hook and journal-slot
stage. The native controller scans the Archive chain for exactly one active
record of each name and SHA-256 checks all three complete records before it
decodes or executes any payload. It then decodes each to the validated
`0x20173000` scratch slot and checks each committed journal token in order.

The builder allows an exact `COMBA`/`COMBB` pair or exact
`COMBA`/`COMBB`/`COMBC` trio as an explicit carrier-payload exclusion. Without
that option, all Archive payloads remain guarded. With it, the builder still
guards every header, other payload, immutable journal byte, and the old hook.
The carrier records are bound by the controller's full-record SHA-256 checks.
The fixture checks that placeholder, finalized-journal, and real-carrier
passes produce identical stage source and journal binding.

The passing trial had 1,424 controller bytes, payloads of 3,104, 3,224, and
3,236 bytes, and three 16,580-byte carrier records. The valid run changed
exactly the first three hook targets and three journal tokens, reached journal
progress 3, and left signed images unchanged with zero resets. A same-size
mutation of any carrier and a corrupt first slot each caused refusal with no
persistent write. An active duplicate `COMBA` was rejected by the emulator's
USB receive path with `BZ` before native scan, so that case does not prove the
native duplicate branch in a guest.

The validator pins screenshot hashes and exact persistent flash deltas. Local
ignored evidence: `.build/raw-combined-three-stage-2oy3e9gw/summary.json`.
This is a bounded host-seeded control, not a guest-installed one-click package
or hardware validation.
