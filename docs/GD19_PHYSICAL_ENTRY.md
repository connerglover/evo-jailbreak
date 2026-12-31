# GD19 physical entry candidate

GD19 is pinned to the audited physical GD18 boundary SHA-256 `9d15eab31f4cbaf48ea7bf14a3a6b986cb96bc5e84bcc49508aac2f6b63d211b` and offline checkpoint `7566289`.

The [GD19 wrapper](../tools/run_gd19_physical_entry.py) uses the frozen [stage-indexed core](../tools/run_v7_data_stage_entry_core.py). Both physical flags remain `False`; the default command reports status without opening a port. No physical GD19 output or one-use lock is created by the guest test.

The core requires source and package pins, the complete reviewed parent chain, device identity, empty Python RAM, 13 Archive exports, fresh GDNEXT83/GDBK19=42, a durable one-use marker and claim before the writer, NATIVE42, and GDNEXT84 postflight. An ambiguous writer result retains its claim and is never replayed automatically.

`python tools/validate_gd19_physical_entry_guest.py` runs a disposable GD19 guest stage through the reviewed batch/resume planner and stops at `AWAIT_REVIEW`. It also tests stale and wrong-status probes, a corrupted target, ambiguous writer, replay, wrong token, and disabled physical CLI. This is emulator evidence; hardware timing and transfer failures remain untested.
