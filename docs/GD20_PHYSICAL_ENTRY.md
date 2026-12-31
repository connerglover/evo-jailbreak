# GD20 physical entry (spent)

The one-use entry completed on hardware. See the
[audited physical result](V7_GD20_PHYSICAL_RESULT.md). Do not run this entry
again.

GD20 is pinned to the independently audited physical GD19 boundary SHA-256 `362d364ca6604894b93abd94a476229db555fc11199ad04146e74ebcbf4a342a` and offline checkpoint `ce9d1f0`.

The [GD20 wrapper](../tools/run_gd20_physical_entry.py) uses the frozen [stage-indexed core](../tools/run_v7_data_stage_entry_core.py). Both physical flags were armed after independent review. The default command reports status without opening a port; exact token and port gates were required before constructing a physical backend. The physical output and one-use lock are now present.

The core requires pinned source and package data, the complete reviewed parent chain, device identity, empty Python RAM, 13 Archive exports, fresh GDNEXT84/GDBK20=42, a durable one-use marker and claim before the writer, NATIVE42, and GDNEXT85 postflight. An ambiguous writer result retains its claim and is never replayed automatically.

`python tools/validate_gd20_physical_entry_guest.py` runs a disposable GD20 guest stage through the reviewed batch/resume planner and stops at `AWAIT_REVIEW`. It also checks stale and wrong-status probes, a corrupted target, ambiguous writer, replay, wrong token, and wrong port. This is emulator evidence; hardware timing and transfer failures remain untested.

If a physical writer call times out or loses its result screenshot, preserve the one-use lock, output, claim, marker, and event log. Never replay GD20 automatically. Reconcile target and Archive status read-only with 13 exports, then obtain a separate reviewed recovery decision. An erased target after an ambiguous call does not authorize replay.

## Armed pins

- Stage core SHA-256: `a8985c58f299641e641d7ade8b0b051fe469e1346cb8f486d82091bfbd2d0e2f`.
- GD20 offline controller SHA-256: `b726fda478a5fb29bf81ce0241cb6a9fa1c9a4222e22e7a7d84a47008e97ed30`.
- GD20 offline validator SHA-256: `df67565a0975261aa225b16a0a2291776ba501aa22e874d6dd8d7aa76019e160`.
- Enabled guest validator SHA-256: `d155d5542978d454ac95a065107073d33f1bbdc2d91ea01bf3edb6881ce9491e`.
- GD20 entry wrapper SHA-256: `161dc95304953ba39a4476b9b406d10006a75e7278be4e18248f8294f08b9702`.
- Exact arm token: `GD20-AFTER-GD19-ONE-USE-b726fda478a5fb29-df67565a0975261a-d155d5542978d454-a8985c58f299641e`.

Hashes above use LF-normalized source bytes.
