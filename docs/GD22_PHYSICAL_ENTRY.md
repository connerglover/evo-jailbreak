# GD22 physical entry (spent)

The one-use entry completed on hardware. See the
[audited physical result](V7_GD22_PHYSICAL_RESULT.md). Do not run this entry
again.

GD22 is pinned to the independently audited physical GD21 boundary SHA-256 `d6b3f683c51749fb77971de57488db3e901be785ef447c82a998fcf463fc5e85` and offline checkpoint `b97deee`.

The [GD22 wrapper](../tools/run_gd22_physical_entry.py) uses the frozen [stage-indexed core](../tools/run_v7_data_stage_entry_core.py). Both physical flags were armed after independent review. The default command reports status without opening a port; exact token and port gates were required before constructing a physical backend. The physical output and one-use lock are now present.

The core requires pinned source and package data, the complete reviewed parent chain, device identity, empty Python RAM, 13 Archive exports, fresh GDNEXT86/GDBK22=42, a durable one-use marker and claim before the writer, NATIVE42, and GDNEXT87 postflight. An ambiguous writer result retains its claim and is never replayed automatically.

`python tools/validate_gd22_physical_entry_guest.py` runs a disposable GD22 guest stage through the reviewed batch/resume planner and stops at `AWAIT_REVIEW`. It also checks stale and wrong-status probes, a corrupted target, ambiguous writer, replay, wrong token, and wrong port. This is emulator evidence; hardware timing and transfer failures remain untested.

If a physical writer call times out or loses its result screenshot, preserve the one-use lock, output, claim, marker, and event log. Never replay GD22 automatically. Reconcile target and Archive status read-only with 13 exports, then obtain a separate reviewed recovery decision. An erased target after an ambiguous call does not authorize replay.

## Armed pins

- Stage core SHA-256: `a8985c58f299641e641d7ade8b0b051fe469e1346cb8f486d82091bfbd2d0e2f`.
- GD22 offline controller SHA-256: `2b8eb72f2322f67e3f543dcc30d04befeaa7e2dc3e7d6c3246ecd614ca565867`.
- GD22 offline validator SHA-256: `69d5968aa3ddfe6ba87e805fb666437de5f91de11c78bddaede6af6c14a6e4ef`.
- Enabled guest validator SHA-256: `04480ab7e8f1578352fffb822c54abc50ed816b9788ec48f3d7fc73a2826a722`.
- GD22 entry wrapper SHA-256: `953dae64f0fe86a6a8c178ce27d9cd763f12e8e46f97118e7db45de987c7b352`.
- Exact arm token: `GD22-AFTER-GD21-ONE-USE-2b8eb72f2322f67e-69d5968aa3ddfe6b-04480ab7e8f15783-a8985c58f299641e`.

Hashes above use LF-normalized source bytes.
