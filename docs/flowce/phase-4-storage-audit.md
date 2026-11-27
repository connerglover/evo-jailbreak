---
title: Phase 4 storage boundary
sidebar_position: 8
---

# Phase 4 storage boundary

The native SmartPad callback runs from an archived `.8mp2` carrier and uses
fixed SRAM for mutable state. The Phase 4 validator sees `EV2CODE` and
`EV2DATA` listed in the guest's USB directory after a fresh boot. This proves
that the **code and initial data carriers** remain in Archive in the emulator.
The callback's event log, selection, and clock snapshot are in `.bss`; they
are not serialized. A fresh boot restores the original SmartPad launcher
slot, so the prototype also needs a new Python install pass before the tile
is hijacked again.

The owner later reported that a **short off/on** retained the Phase 6
SmartPad hook and its selected **NIGHT** theme on hardware. That observation
is consistent with standby RAM retention. It does not show that the theme
was written to Archive or would survive the longer loading-screen boot;
that physical check is still pending. See the
[hardware results](hardware-results-2026-11-26.md).

A later [Phase 7 emulator check](phase-7.md#fresh-boot-emulator-recovery)
started a fresh guest with the Phase 6 NIGHT hook previously active. The
Archive carriers remained, the SmartPad slot returned to the original,
and reinstalling opened PAPER with empty input and history. This strengthens
the emulator distinction between carrier retention and mutable app state;
it is not a physical long-off result or a persistent-storage API.

The firmware-backed USB resource path
`hh01/inf/res?name=directory&gotohome=1` lists variables, and
`hh01/xfr/var?...&memtarget=1` can write an Archive variable when a connected
host sends it. Earlier physical USB evidence confirms the official desktop
client can write and read an L1 variable. These are **host-to-guest**
operations. They do not identify a callable native save/update function for
an app running inside SmartPad.

The firmware and emulator material also identify a QSPI flash controller and
mapped Archive pages. Those are lower-level storage mechanisms, not a file
API. Writing a guessed page from the native callback could corrupt the OS
variable manager's metadata and would not provide atomic saves, naming,
versioning, or recovery. The current loader only *reads* the archived code
and data through the flash mapping.

A later [FlowEVO session diagnostic](session-ram-diagnostic.md) verified the
original FlowCE `session.xw` serializer and File → Load session path in the
guest emulator. A 123-byte record was written into a bounded RAM buffer,
selected in the original File menu, and read back by native
`load_console_state_smem()`. This confirms the application-level format and
guest UI route. The buffer is cleared during native Quit; it provides no
Archive persistence or physical-hardware storage proof.

A later [native Archive writer test](archive-writer-diagnostic.md) identified
the OS service sequence and retained a fixed list across a fresh emulator
boot. The [session transport test](session-archive-transport.md) then archived
an upstream FlowCE session sample and read it natively after a fresh boot.
The subsequent [live Archive trial](session-archive-transport.md#live-upstream-sessionxw-save-and-fresh-boot-restore)
connected the running FlowEVO session file calls to two Archive slots,
restored the latest session after fresh boot, and recovered the prior slot
after deliberate CRC corruption. None of these trials establishes hardware
behavior.
An [isolated delete test](session-archive-transport.md#isolated-delete-service-test)
also removed the scratch module through the native OS wrapper, then verified
its absence after a fresh emulator boot. Two-slot replacement works for the
tested emulator sequence; power loss and storage pressure remain untested.

## Required next proof

1. Trace and validate the remaining ownership, error, and replacement
   contracts of the OS 7.1.0.4421 Archive service. The nonsecure create/write
   call sequence has now been observed and called in the emulator.
2. Promote the emulator's versioned, two-slot `session.xw` trial only after
   validating the service contract and RAM ownership. Keep the previous
   record recoverable on a failed write and use only scratch names.
3. Extend the completed fresh-boot and CRC-corruption checks to interrupted
   writes, capacity pressure, and Archive garbage collection before calling
   the adapter complete.
4. Repeat the procedure on physical hardware later. Archive retention and
   filesystem behavior on the emulator cannot establish the physical result.

Until that proof exists, Phase 4's persistent-storage emulator exit is open.
The display, input, font, clock, and cleanup results remain independently
reproducible in [the Phase 4 record](phase-4.md).
