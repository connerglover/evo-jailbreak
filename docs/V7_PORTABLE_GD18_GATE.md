# Portable v7 GD18 gate (offline only)

`tools/run_v7_portable_gd18_gate.py --zip <portable-v7.zip>` checks the
portable ZIP, its 63 canonical payload hashes, the saved 13 visible Archive
exports, and the independently reviewed GD17 certificate chain. It binds
portable `stage-18-data.py` and `GDNEXT.py` to the canonical GD18 writer and
status probe. The pinned portable ZIP SHA-256 is
`8fda3bd47f57cc9bf82b98e64d95af83a942cd9fea48f05e70473b5225333951`.
The reviewed GD17 certificate SHA-256 is
`5af47b8860b2613e9386404ccc94710044570750699c1c52a8c8ac3861916570`.

The next stage requires fresh read-only results: `GDNEXT 82` and
`GDBK18 42`. `verify_snapshot()` accepts captured screenshots plus their
observation records, a device-info response, and all 13 exported variable
bytes. It checks screenshot hashes and OCR, program hashes, capture order,
the five-minute freshness bound, device identity, and exact backup hashes.
The caller supplies this evidence; the gate does not capture it. A
successful fake or guest snapshot cannot establish the current device state.

`review_once()` verifies the package and snapshot together, then writes an
offline review receipt using exclusive creation. It refuses replay at the
same path. The receipt records review of supplied evidence and the portable
ZIP hash, not permission to run GD18. The existing physical GD18 controller
has its own separate one-use entry lock and review process.

Run `python tools/validate_v7_portable_gd18_gate.py` for the fake/guest
controls. It uses saved GD18 guest screenshots and the saved 13-variable
baseline. Wrong identity, status, target, freshness, export, and parent
certificate refuse. Replaying the receipt and passing `--port` or `--probe`
also refuse. The gate has no USB transport or flash writer.

`docs/V7_PORTABLE_USB_GATE.md` describes an older, GCFIXB-specific GCRES
snapshot. Its package verification remains useful, but that snapshot is
historical and must not be treated as the current GD17 device layout.
