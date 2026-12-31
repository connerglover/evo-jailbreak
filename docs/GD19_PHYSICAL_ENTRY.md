# GD19 physical entry (spent)

The one-use entry completed on hardware. See the
[audited physical result](V7_GD19_PHYSICAL_RESULT.md). Do not run this entry
again.

GD19 is pinned to the audited physical GD18 boundary SHA-256 `9d15eab31f4cbaf48ea7bf14a3a6b986cb96bc5e84bcc49508aac2f6b63d211b` and offline checkpoint `7566289`.

The [GD19 wrapper](../tools/run_gd19_physical_entry.py) uses the frozen [stage-indexed core](../tools/run_v7_data_stage_entry_core.py). Both physical flags were armed after independent review. The default command reports status without opening a port; the exact token and port gates were required before constructing a physical backend. The physical output and one-use lock are now present.

The core requires source and package pins, the complete reviewed parent chain, device identity, empty Python RAM, 13 Archive exports, fresh GDNEXT83/GDBK19=42, a durable one-use marker and claim before the writer, NATIVE42, and GDNEXT84 postflight. An ambiguous writer result retains its claim and is never replayed automatically.

`python tools/validate_gd19_physical_entry_guest.py` runs a disposable GD19 guest stage through the reviewed batch/resume planner and stops at `AWAIT_REVIEW`. It also tests stale and wrong-status probes, a corrupted target, ambiguous writer, replay, wrong token, and wrong port. This is emulator evidence; hardware timing and transfer failures remain untested.

If a physical writer call times out or loses its result screenshot, preserve the one-use lock, output, claim, marker, and event log. Never replay GD19 automatically. Reconcile target and Archive status read-only with 13 exports, then obtain a separate reviewed recovery decision. An erased target after an ambiguous call does not authorize replay.

## Armed pins

- Stage core SHA-256: `a8985c58f299641e641d7ade8b0b051fe469e1346cb8f486d82091bfbd2d0e2f`.
- GD19 offline controller SHA-256: `4eb4cecd60c3d8a58fb29887b4e647ea498b99789573a66686e20f38252a2793`.
- GD19 offline validator SHA-256: `8bc27f7124a746a4ec43385b2c07452fe34c5d6389a8602ed1fde49860817a9c`.
- Enabled guest validator SHA-256: `74e655327be9e4d06dc073d692f1daa76eee3f739f34186be44e412274db8fe9`.
- GD19 entry wrapper SHA-256: `1fb1ec1a8eef528e70db844dfce0ab1a5d000539aab20225755781510fe114e8`.
- Exact arm token: `GD19-AFTER-GD18-ONE-USE-4eb4cecd60c3d8a5-8bc27f7124a746a4-74e655327be9e4d0-a8985c58f299641e`.

Hashes above use LF-normalized source bytes.
