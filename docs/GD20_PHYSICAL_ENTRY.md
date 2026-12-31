# GD20 physical entry candidate

GD20 is pinned to the independently audited physical GD19 boundary SHA-256 `362d364ca6604894b93abd94a476229db555fc11199ad04146e74ebcbf4a342a` and offline checkpoint `ce9d1f0`.

The [GD20 wrapper](../tools/run_gd20_physical_entry.py) uses the frozen [stage-indexed core](../tools/run_v7_data_stage_entry_core.py). Both physical flags remain `False`; the default command reports status without opening a port. The guest test creates no physical GD20 output or one-use lock.

The core requires pinned source and package data, the complete reviewed parent chain, device identity, empty Python RAM, 13 Archive exports, fresh GDNEXT84/GDBK20=42, a durable one-use marker and claim before the writer, NATIVE42, and GDNEXT85 postflight. An ambiguous writer result retains its claim and is never replayed automatically.

`python tools/validate_gd20_physical_entry_guest.py` runs a disposable GD20 guest stage through the reviewed batch/resume planner and stops at `AWAIT_REVIEW`. It also checks stale and wrong-status probes, a corrupted target, ambiguous writer, replay, wrong token, and disabled physical CLI. This is emulator evidence; hardware timing and transfer failures remain untested.
