# v6 physical trial gates

This is the review sequence for the owner's TI-84 Evo on OS 7.1.0.4421.
The v6 USB controllers currently reject all hardware probe, transfer, and
install modes. No v6 stage has run on the calculator. Keep SmartPad closed
while USB is attached.

## Current device evidence

1. With WebTILP disconnected, run the [read-only USB preflight](V6_READONLY_PREFLIGHT.md)
   to save and verify all 13 visible Archive exports. Keep the resulting
   `summary.json` and exported files together.
2. Run the v6 `GDNEXT` native probe in Python only after checking its exact
   file hash against the local v6 manifest. Cross-check the OS, active hidden
   GCFIXB record, chain length, free address, and erased target with an
   independent read-only Archive probe. Preserve the exact printed lines.
3. Capture a fresh Archive inventory and data-hash baseline for every active
   record. Compare it with the saved user-variable exports and the pinned App
   records. Stop if any variable or hidden record is missing or different.

The USB preflight cannot see the hidden hook or prove the target span is
erased. The native probes cannot replace the visible-variable export.
Historical physical results are a reference, not a current preflight.

## Installation review

Build a device-bound package only after all three current-device checks
agree. Review its manifest, stage hashes, exact target addresses, record
ordering, and recovery copy before enabling a writer. Run one guarded stage
at a time, recording its result and the next read-only status. A reset,
ambiguous transfer, or unexpected status ends that trial until a read-only
recheck explains the state. Do not repeat a writer merely because its result
was not seen.

After installation, check postflight and the visible-variable export again.
Then test Home, the Apps list, EvoColor launch, selected and idle icon colors,
OS GarbageCollect, the Apps list after compaction, Reset RAM, and an ordinary
power cycle as separate observations. Compare Archive and signed-image hashes
at the appropriate boundaries. Open SmartPad only with USB unplugged.

The [v6 emulator evidence](V6_PACKAGE.md) covers staged writes, several
partial-write and transfer interruptions, GC, and focus colors. Physical
WebTILP RAM exhaustion and arbitrary cable loss during a flash write remain
unmeasured; this trial cannot infer those outcomes from the emulator.
