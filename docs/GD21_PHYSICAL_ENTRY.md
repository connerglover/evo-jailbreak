# GD21 physical entry (spent)

The one-use entry completed on hardware. See the
[audited physical result](V7_GD21_PHYSICAL_RESULT.md). Do not run this entry
again.

GD21 is pinned to the independently audited physical GD20 boundary SHA-256 `077118c8cbbc1c948cdc15f4bb594d3632c88f5d6426e0f277375bc6dbbd7fb7` and offline checkpoint `0851d58`.

The [GD21 wrapper](../tools/run_gd21_physical_entry.py) uses the frozen [stage-indexed core](../tools/run_v7_data_stage_entry_core.py). Both physical flags were armed after independent review. The default command reports status without opening a port; exact token and port gates were required before constructing a physical backend. The physical output and one-use lock are now present.

The core requires pinned source and package data, the complete reviewed parent chain, device identity, empty Python RAM, 13 Archive exports, fresh GDNEXT85/GDBK21=42, a durable one-use marker and claim before the writer, NATIVE42, and GDNEXT86 postflight. An ambiguous writer result retains its claim and is never replayed automatically.

`python tools/validate_gd21_physical_entry_guest.py` runs a disposable GD21 guest stage through the reviewed batch/resume planner and stops at `AWAIT_REVIEW`. It also checks stale and wrong-status probes, a corrupted target, ambiguous writer, replay, wrong token, and wrong port. This is emulator evidence; hardware timing and transfer failures remain untested.

If a physical writer call times out or loses its result screenshot, preserve the one-use lock, output, claim, marker, and event log. Never replay GD21 automatically. Reconcile target and Archive status read-only with 13 exports, then obtain a separate reviewed recovery decision. An erased target after an ambiguous call does not authorize replay.

## Armed pins

- Stage core SHA-256: `a8985c58f299641e641d7ade8b0b051fe469e1346cb8f486d82091bfbd2d0e2f`.
- GD21 offline controller SHA-256: `4f642c63c690f286cbde6a4f2606d7aaef599bb117bafe6e67876eeefa7aba3e`.
- GD21 offline validator SHA-256: `48611de8d080c99949814fb0e5940bd25f64c51902bdf774f360745b830ecd1a`.
- Enabled guest validator SHA-256: `81406882a81d6de0c4b49b24f2be5ae1434d2c9e3bded97589d165627f7cf825`.
- GD21 entry wrapper SHA-256: `9625c119c54003a8b88eda52771d7c1a43c2d3ccd45db5f0479d4ea17386d98b`.
- Exact arm token: `GD21-AFTER-GD20-ONE-USE-4f642c63c690f286-48611de8d080c999-81406882a81d6de0-a8985c58f299641e`.

Hashes above use LF-normalized source bytes.
