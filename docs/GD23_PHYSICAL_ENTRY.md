# GD23 physical entry (spent, postflight ambiguous)

One guarded COM4 attempt captured prewrite `GDNEXT 87`, `GDBK23 42`, and
writer `NATIVE 42`. Its postwrite `GDNEXT` transfer and run began, but the
USB result screenshot failed with a serial device error. The claim, marker,
and one-use lock are present; `boundary.json` is absent. Do not invoke this
entry again or treat GD23 as a GD24 parent until a separately reviewed
read-only reconciliation establishes its target state and user-data retention.
The calculator owner subsequently read `GDNEXT 88` on the display. This is
a user-reported postflight observation, not a captured USB screenshot or a
target-block readback.

GD23 is pinned to the committed physical GD22 boundary SHA-256 `9229d5452033e0a469761177b98800d11fa9ecfc6db9145f49485ab9ec172ee6` and offline checkpoint `8a33c82`.

The [GD23 wrapper](../tools/run_gd23_physical_entry.py) uses the frozen [stage-indexed core](../tools/run_v7_data_stage_entry_core.py). Both physical flags are armed for independent review. The default command reports status without opening a port; exact token and port gates are required before constructing a physical backend. The guest test creates no physical GD23 output or one-use lock.

The core requires pinned source and package data, the complete reviewed parent chain, device identity, empty Python RAM, 13 Archive exports, fresh GDNEXT87/GDBK23=42, a durable one-use marker and claim before the writer, NATIVE42, and GDNEXT88 postflight. An ambiguous writer result retains its claim and is never replayed automatically.

`python tools/validate_gd23_physical_entry_guest.py` runs a disposable GD23 guest stage through the reviewed batch/resume planner and stops at `AWAIT_REVIEW`. It also checks stale and wrong-status probes, a corrupted target, ambiguous writer, replay, wrong token, and wrong port. The persistent Archive delta is limited to GD23's 256-byte block; transient guest flash state may also change. This is emulator evidence; hardware timing and transfer failures remain untested.

If a physical writer call times out or loses its result screenshot, preserve the one-use lock, output, claim, marker, and event log. Never replay GD23 automatically. Reconcile target and Archive status read-only with 13 exports, then obtain a separate reviewed recovery decision. An erased target after an ambiguous call does not authorize replay.

## Armed pins

- Stage core SHA-256: `a8985c58f299641e641d7ade8b0b051fe469e1346cb8f486d82091bfbd2d0e2f`.
- GD23 offline controller SHA-256: `ad9b9e5b1661a72681efb2efaf047fbc56efe80fd4639f09a288b5d784d5b78e`.
- GD23 offline validator SHA-256: `133fc283d4e17e1523f4fa1dd97636a30d885a93ed78ebcf76efe1f554276b43`.
- Enabled guest validator SHA-256: `a89cb168e0a29247c5d931747c62b4b84c47aef28259420492e5f9050c39cc10`.
- GD23 entry wrapper SHA-256: `bf8c0fb7bed0094bf4d5d0f7be1b941ba11c0d85a30ab4a9451edf10987dc0d9`.
- Exact arm token: `GD23-AFTER-GD22-ONE-USE-ad9b9e5b1661a726-133fc283d4e17e15-a89cb168e0a29247-a8985c58f299641e`.

Hashes above use LF-normalized source bytes.
