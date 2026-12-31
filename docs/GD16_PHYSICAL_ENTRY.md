# GD16 physical entry candidate

GD16 is pinned to the independently audited physical GD15 boundary SHA-256 `cd4268223f3f59ee26b818340c7aee547481f0ca474c8d56c7d71f7f26477785`.

The [GD16 wrapper](../tools/run_gd16_physical_entry.py) uses the frozen [stage-indexed core](../tools/run_v7_data_stage_entry_core.py). Both physical entry flags remain `False`. Default invocation prints status without opening a port; a physical invocation is refused before constructing a backend.

The fixed GD16 output directory and entry lock are stage-specific and one-use. The controller checks exact source, package, parent, identity, empty Python RAM, 13 Archive exports, and fresh GDNEXT80/GDBK16=42 screenshots. It creates an independent marker and claim before the writer. An ambiguous writer result retains both and must not be replayed automatically. A successful writer requires NATIVE42 and GDNEXT81 postflight with 13 exports before its boundary certificate is created.

`python tools/validate_gd16_physical_entry_guest.py` exercises a disposable emulator flash copy and refusal paths. This is guest evidence only; USB timing, transfer failures, and calculator behavior remain untested for GD16. Independent review is required before either physical flag changes.
