# GD17 physical entry candidate

GD17 is pinned to the independently audited physical GD16 boundary SHA-256 `fd44dabe18895cfa9f013b8e4a02a656434a5551156d4db60530c3cec3d1a8e7`.

The [GD17 wrapper](../tools/run_gd17_physical_entry.py) uses the frozen [stage-indexed core](../tools/run_v7_data_stage_entry_core.py). Both physical flags remain `False`. Its default invocation reports status without opening a port, and a physical invocation is refused before constructing a backend.

The core verifies exact package and source hashes, the reviewed parent chain, identity, empty Python RAM, 13 Archive exports, fresh GDNEXT81/GDBK17=42 screenshots, a one-use claim and marker before the writer, NATIVE42, and GDNEXT82 postflight. An ambiguous writer result retains its evidence and cannot be replayed automatically.

`python tools/validate_gd17_physical_entry_guest.py` exercises a disposable emulator flash copy. Its success path uses the [reviewed batch/resume planner](../tools/run_v7_reviewed_batch_resume.py) to select GD17, invokes the frozen core once, and stops at `AWAIT_REVIEW`. Stale, wrong-status, corrupt-target, ambiguous-writer, replay, wrong-token, and disabled physical paths are refusal controls. This is guest evidence only; physical USB timing, transfer failure, and calculator behavior remain untested for GD17.
