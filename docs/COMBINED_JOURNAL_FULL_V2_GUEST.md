# Full v2 journal sequence in the emulator

`tools/validate_combined_journal_full_v2_guest.py` started from the pinned OS
7.1.0.4421 Archive image and a guest-created, guest-finalized `EVJOUR` v2
record. A host generated and measured each guarded program. The emulator guest
then ran stage programs 0–41 and committed slots 0–41, one stage and one slot
at a time. Each write changed only its expected Archive span; the signed image
was byte-identical. The run is saved at
`.build/journal-full-v2-guest-8agh7n6k/summary.json`.

Stage 20 completed before its slot was written. The image cold-booted with that
slot erased, the host classified the stage as complete, and the guest committed
the slot without running stage 20 again. After slot 41, the guest wrote the two
four-byte terminal intent words, cold-booted, then wrote the new hook's
four-byte magic last. The resulting journal and hook passed a cold Home check;
the OS directory exposed `EVJOUR`.

`tools/validate_combined_journal_full_v2_postflight.py` copied the completed
image to a separate disposable flash. Its passing run with separate artifact
names for both Reset RAM checks is at
`.build/journal-full-v2-guest-8agh7n6k/postflight-v2-n3d3ha7z/summary.json`.
Reset RAM returned to Home before and after GarbageCollect. The selected and
idle EvoColor icons differed and the idle icon settled. The Apps list opened
before and after GarbageCollect. GarbageCollect relocated `EVJOUR` while
preserving its complete record byte-for-byte; the token chain still decoded.
All active Archive records and signed image bytes matched their pre-GC values.
The `pre-gc-reset-*` and `post-gc-reset-*` reports and screenshots are both
retained in that directory. An earlier passing run used the same `reset-*`
filenames twice, so its first Reset RAM artifacts were overwritten.

Two earlier postflight copies remain as harness failures. The first expected a
per-command reset count after the OS Reset RAM flow, although the emulator
reports that reset cumulatively in the loaded state. The second used the
address-sensitive install `action()` after GarbageCollect relocated the stage
targets. The passing run uses the cumulative reset count and checks the
relocated journal with `read()`; those copies are not installation failures.

This is an emulator-only, host-driven sequence. The stopped v1 image described
in `COMBINED_JOURNAL_FULL_GUEST_BOUNDARY.md` was not retried. The new protocol
still needs an independent boot handoff to recover autonomously if power or RAM
is lost after retiring the old hook and before activating the new one. No
physical calculator was accessed or validated by this run.
