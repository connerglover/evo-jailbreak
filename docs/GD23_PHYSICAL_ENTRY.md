# GD23 physical entry candidate

GD23 is pinned to the committed physical GD22 boundary SHA-256 `9229d5452033e0a469761177b98800d11fa9ecfc6db9145f49485ab9ec172ee6` and offline checkpoint `8a33c82`.

The [GD23 wrapper](../tools/run_gd23_physical_entry.py) uses the frozen [stage-indexed core](../tools/run_v7_data_stage_entry_core.py). Both physical flags remain `False`; the default command reports status without opening a port. The guest test creates no physical GD23 output or one-use lock.

The core requires pinned source and package data, the complete reviewed parent chain, device identity, empty Python RAM, 13 Archive exports, fresh GDNEXT87/GDBK23=42, a durable one-use marker and claim before the writer, NATIVE42, and GDNEXT88 postflight. An ambiguous writer result retains its claim and is never replayed automatically.

`python tools/validate_gd23_physical_entry_guest.py` runs a disposable GD23 guest stage through the reviewed batch/resume planner and stops at `AWAIT_REVIEW`. It also checks stale and wrong-status probes, a corrupted target, ambiguous writer, replay, wrong token, and disabled physical CLI. The persistent Archive delta is limited to GD23's 256-byte block; transient guest flash state may also change. This is emulator evidence; hardware timing and transfer failures remain untested.
