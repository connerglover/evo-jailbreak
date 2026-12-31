# Portable v7 package gate (USB disabled)

This gate's `GCRES` snapshot describes the earlier GCFIXB layout. For the
reviewed GD17 / GD18 boundary, use the separate offline adapter in
`docs/V7_PORTABLE_GD18_GATE.md`.

`tools/run_v7_portable_usb.py --zip <portable-v7.zip>` verifies the new
explicit-input package **offline**. It pins the whole ZIP SHA-256
`8fda3bd47f57cc9bf82b98e64d95af83a942cd9fea48f05e70473b5225333951`
and the separate checked-in hash inventory for all 63 payload files. The
inventory covers every guarded stage and archived wrapper. The gate checks
the pinned source flash identity, active `GCFIXB` fingerprint, target
addresses, 41-stage sequence, five-wrapper order, and the 13 saved visible
Archive exports against their original checksummed baseline.

`verify_snapshot()` accepts a supplied info response, `GCRES` lines, and 13
exported byte strings. It requires the pinned device identity, exact
`GCSPACE`/`GCAPPS` layout, and byte-identical exports. It never obtains those
values itself. The saved baseline is historical; matching it in a fake test
does not establish the calculator's current state.

`python tools/validate_v7_portable_usb_gate.py` passed with the disposable
portable package. A fake positive matched 13 exports; changed identity,
occupied target, and changed export controls refused. A changed ZIP stage
also refused. `--port COM_FAKE --install` and `--probe` both exited before any
port access. Evidence: ignored `.build/v7-portable-gate-iwo6gcl9/summary.json`.

The adapter has **no physical transfer mode**. The original
`run_resident_v7_usb.py` retains its older ZIP pin and is unchanged. Before
any physical use of the portable package, a separate reviewed controller
would need a fresh live device identity, GCRES/GDNEXT, all 13 exports, the
existing one-use writer journal and recovery state, and a supervised flash
plan. This offline adapter does not authorize or perform those actions.
