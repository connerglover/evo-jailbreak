# GD22 physical entry candidate

GD22 is pinned to the independently audited physical GD21 boundary SHA-256 `d6b3f683c51749fb77971de57488db3e901be785ef447c82a998fcf463fc5e85` and offline checkpoint `b97deee`.

The [GD22 wrapper](../tools/run_gd22_physical_entry.py) uses the frozen [stage-indexed core](../tools/run_v7_data_stage_entry_core.py). Both physical flags remain `False`; the default command reports status without opening a port. The guest test creates no physical GD22 output or one-use lock.

The core requires pinned source and package data, the complete reviewed parent chain, device identity, empty Python RAM, 13 Archive exports, fresh GDNEXT86/GDBK22=42, a durable one-use marker and claim before the writer, NATIVE42, and GDNEXT87 postflight. An ambiguous writer result retains its claim and is never replayed automatically.

`python tools/validate_gd22_physical_entry_guest.py` runs a disposable GD22 guest stage through the reviewed batch/resume planner and stops at `AWAIT_REVIEW`. It also checks stale and wrong-status probes, a corrupted target, ambiguous writer, replay, wrong token, and disabled physical CLI. This is emulator evidence; hardware timing and transfer failures remain untested.
