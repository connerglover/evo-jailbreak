# GD21 physical entry candidate

GD21 is pinned to the independently audited physical GD20 boundary SHA-256 `077118c8cbbc1c948cdc15f4bb594d3632c88f5d6426e0f277375bc6dbbd7fb7` and offline checkpoint `0851d58`.

The [GD21 wrapper](../tools/run_gd21_physical_entry.py) uses the frozen [stage-indexed core](../tools/run_v7_data_stage_entry_core.py). Both physical flags remain `False`; the default command reports status without opening a port. The guest test creates no physical GD21 output or one-use lock.

The core requires pinned source and package data, the complete reviewed parent chain, device identity, empty Python RAM, 13 Archive exports, fresh GDNEXT85/GDBK21=42, a durable one-use marker and claim before the writer, NATIVE42, and GDNEXT86 postflight. An ambiguous writer result retains its claim and is never replayed automatically.

`python tools/validate_gd21_physical_entry_guest.py` runs a disposable GD21 guest stage through the reviewed batch/resume planner and stops at `AWAIT_REVIEW`. It also checks stale and wrong-status probes, a corrupted target, ambiguous writer, replay, wrong token, and disabled physical CLI. This is emulator evidence; hardware timing and transfer failures remain untested.
