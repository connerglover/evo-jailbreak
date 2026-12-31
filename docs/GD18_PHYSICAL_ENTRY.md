# GD18 physical entry candidate

GD18 is pinned to the audited physical GD17 boundary SHA-256 `5af47b8860b2613e9386404ccc94710044570750699c1c52a8c8ac3861916570`.

The [GD18 wrapper](../tools/run_gd18_physical_entry.py) uses the frozen [stage-indexed core](../tools/run_v7_data_stage_entry_core.py). Both physical flags remain `False`. Default invocation prints status without opening a port; a physical invocation is refused before constructing a backend.

The core verifies the source, package, parent evidence, device identity, empty Python RAM, 13 Archive exports, fresh GDNEXT82/GDBK18=42, one-use claim and marker, NATIVE42, and GDNEXT83 postflight. An ambiguous writer result retains its claim and cannot be replayed automatically.

`python tools/validate_gd18_physical_entry_guest.py` tests one disposable GD18 block through the reviewed batch/resume planner, then stops at `AWAIT_REVIEW`. Stale, wrong-status, corrupted-target, ambiguous-writer, replay, wrong-token, and disabled-physical cases are refusal controls. This is guest evidence only; calculator timing and USB failures remain untested.
