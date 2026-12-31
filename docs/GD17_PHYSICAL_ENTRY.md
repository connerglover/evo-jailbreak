# GD17 physical entry candidate

GD17 is pinned to the independently audited physical GD16 boundary SHA-256 `fd44dabe18895cfa9f013b8e4a02a656434a5551156d4db60530c3cec3d1a8e7`.

The [GD17 wrapper](../tools/run_gd17_physical_entry.py) uses the frozen [stage-indexed core](../tools/run_v7_data_stage_entry_core.py). Both physical flags are armed after independent review. Its default invocation reports status without opening a port; exact token and port gates are required before constructing a physical backend.

The core verifies exact package and source hashes, the reviewed parent chain, identity, empty Python RAM, 13 Archive exports, fresh GDNEXT81/GDBK17=42 screenshots, a one-use claim and marker before the writer, NATIVE42, and GDNEXT82 postflight. An ambiguous writer result retains its evidence and cannot be replayed automatically.

`python tools/validate_gd17_physical_entry_guest.py` exercises a disposable emulator flash copy with both flags armed. Its success path uses the [reviewed batch/resume planner](../tools/run_v7_reviewed_batch_resume.py) to select GD17, invokes the frozen core once, and stops at `AWAIT_REVIEW`. Stale, wrong-status, corrupt-target, ambiguous-writer, replay, wrong-token, and wrong-port paths are refusal controls. This is guest evidence only; physical USB timing, transfer failure, and calculator behavior remain untested for GD17.

If a physical writer call times out or loses its result screenshot, preserve the one-use lock, output, claim, marker, and event log. Do not replay GD17 automatically. Reconcile the block and Archive status with read-only probes and 13 exports, then obtain a separate reviewed recovery decision before another write. An erased target after an ambiguous call does not authorize replay.

## Armed pins

- Stage core SHA-256: `a8985c58f299641e641d7ade8b0b051fe469e1346cb8f486d82091bfbd2d0e2f`.
- GD17 offline controller SHA-256: `f17a4fc89f85d2ff22c36e512417aaee4493ad457b645a3bfd7a4e13a35d573c`.
- GD17 offline validator SHA-256: `5142649cf93ca2966f9fde7b1a257040ddda99f255dd99d4a13f44c86d21c6be`.
- Enabled guest validator SHA-256: `204a8fe7e24ad84004861fb9ee652cd9147674e7fbd3318ae9024f66d78bcfbc`.
- GD17 entry wrapper SHA-256: `c5f46464604353bae515ee452b7a3b61d90d8f8f6a6636eafc261bc6b4e027d7`.
- Exact arm token: `GD17-AFTER-GD16-ONE-USE-f17a4fc89f85d2ff-5142649cf93ca296-204a8fe7e24ad840-a8985c58f299641e`.

Hashes above use LF-normalized source bytes.
