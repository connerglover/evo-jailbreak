# GD18 physical entry (spent)

The one-use entry completed on hardware. See the
[audited physical result](V7_GD18_PHYSICAL_RESULT.md). Do not run this entry
again.

GD18 is pinned to the audited physical GD17 boundary SHA-256 `5af47b8860b2613e9386404ccc94710044570750699c1c52a8c8ac3861916570`.

The [GD18 wrapper](../tools/run_gd18_physical_entry.py) uses the frozen [stage-indexed core](../tools/run_v7_data_stage_entry_core.py). Both physical flags are armed after independent review. Default invocation prints status without opening a port; exact token and port gates are required before constructing a physical backend.

The core verifies the source, package, parent evidence, device identity, empty Python RAM, 13 Archive exports, fresh GDNEXT82/GDBK18=42, one-use claim and marker, NATIVE42, and GDNEXT83 postflight. An ambiguous writer result retains its claim and cannot be replayed automatically.

`python tools/validate_gd18_physical_entry_guest.py` tests one disposable GD18 block through the reviewed batch/resume planner with both flags armed, then stops at `AWAIT_REVIEW`. Stale, wrong-status, corrupted-target, ambiguous-writer, replay, wrong-token, and wrong-port cases are refusal controls. This is guest evidence only; calculator timing and USB failures remain untested.

If a physical writer call times out or loses its result screenshot, preserve the one-use lock, output, claim, marker, and event log. Do not replay GD18 automatically. Reconcile the block and Archive status read-only with 13 exports, then obtain a separate reviewed recovery decision. An erased target after an ambiguous call does not authorize replay.

## Armed pins

- Stage core SHA-256: `a8985c58f299641e641d7ade8b0b051fe469e1346cb8f486d82091bfbd2d0e2f`.
- GD18 offline controller SHA-256: `fa4b312ff1aa50caa8601aa4bcad0608112db0457e570187e1ae5881dd32b8e5`.
- GD18 offline validator SHA-256: `21d1ced09081bbc4706fc4cf5d0f7165393550e35039b880b10def3f63caa997`.
- Enabled guest validator SHA-256: `ebd8cb6f277bcaa7d70671e50425ec74e78b092e1f1956b6e87f4833a06999a4`.
- GD18 entry wrapper SHA-256: `3b0da53c32cdff3ce3b2bdb3f3cc1dda703b3d62a9ff95fe7ae844792594f075`.
- Exact arm token: `GD18-AFTER-GD17-ONE-USE-fa4b312ff1aa50ca-21d1ced09081bbc4-ebd8cb6f277bcaa7-a8985c58f299641e`.

Hashes above use LF-normalized source bytes.
