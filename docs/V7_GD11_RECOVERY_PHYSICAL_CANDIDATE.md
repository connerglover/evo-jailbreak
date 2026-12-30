# Armed GD11 physical recovery controller

`tools/run_gd11_recovery_physical_candidate.py` has no direct port or write
CLI. Its reviewed writer flag is enabled for the guarded one-use entry in
`tools/run_gd11_recovery_usb_entry.py`. The distinct one-use writer has now
completed; see [the physical result](V7_GD11_PHYSICAL_RESULT.md). Its claim
and boundary must remain in place.

The fixed one-use claim path is
`.build/usb-control/v7-hardware-probe-2026-12-29-a/GD11-recovery-one-use-claim.json`.
The distinct GD12-consumable boundary path is adjacent as
`GD11-recovery-boundary.json`. Both use exclusive creation, file fsync, and
containing-directory flush. An independent one-use marker at
`.build/usb-control/v7-gd11-distinct-recovery-2026-12-30-a/GD11-recovery-evidence-claim.json`
is created first and bound by SHA-256 into the global claim and boundary.
Deleting the global claim alone therefore does not permit replay. The claim
binds the pinned original ambiguous
GD11 journal and writer intent, device identity, v7 package, and GDR11 v2
writer. It is created before any recovery write and remains after an ambiguous
result. The original GD11 journal and intent are only read and rechecked on
every success or failure path. The boundary has kind
`distinct_GDR11_recovery_boundary_v1`; it does not forge an event into GD11.
It records the writer start time so a later GD12 gate can validate historical
probe freshness without expiring a valid recovery certificate.

The DesktopUsb adapter's screenshots and transport events belong in a
separate fixed directory,
`.build/usb-control/v7-gd11-distinct-recovery-2026-12-30-a`.
It requires a fresh `GDNEXT 75` and `GDBLOCK 42`, verifies each screenshot's
path, SHA-256, OCR, program hash, and paired `before_run`/`result_captured`
transport events, and checks 13 visible Archive exports. It cleans only the
named RAM probe after its result and verifies RAM is empty before proceeding.
After the backup, it rechecks identity, screenshot integrity, and probe age.
The two read-only probe screens must each be at most five minutes old at the
write boundary, matching the established v7 stage gate.
The writer result must be `NATIVE 42`; postflight must be a new `GDNEXT 76`
capture after the writer, followed by another 13-export comparison. The
adapter gives Archive exports and screenshots a 90-second timeout. Its
`screenshot()` method removes any stale image, calls `--screenshot` exactly
once, and propagates a timeout without retry.

`python tools/validate_gd11_recovery_physical_candidate.py` uses fake
screens and an injected backend. It passed success, fixed-claim replay,
occupied target, changed backup, stale or altered screen, missing `before_run`,
ambiguous writer, deleted-claim replay, and screenshot-timeout controls. It
never opens COM4 or modifies the original physical journal or intent.
`tools/validate_gd11_recovery_entry_guest.py` also passed the full entry and
adapter path in disposable emulator flash, with an exact GD11 persistent
flash delta and unchanged signed image. Physical USB timing and exports
remain unverified by that guest test.

## Interrupted entry

The USB entry claims its fixed evidence directory before contacting
the device. A failure during identity, exports, probes, or their RAM cleanup
therefore blocks a second invocation even if no recovery writer ran. Preserve
the directory, transport events, screenshots, RAM listing, and the original
GD11 evidence. Inspect whether `before_transfer` or `before_run` occurred for
`GDR11` and read the target through a separately reviewed probe before any
recovery plan. Do not delete the directory or reuse its arm token to retry.
