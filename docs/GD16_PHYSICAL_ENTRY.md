# GD16 physical entry candidate

GD16 is pinned to the independently audited physical GD15 boundary SHA-256 `cd4268223f3f59ee26b818340c7aee547481f0ca474c8d56c7d71f7f26477785`.

The [GD16 wrapper](../tools/run_gd16_physical_entry.py) uses the frozen [stage-indexed core](../tools/run_v7_data_stage_entry_core.py). Both physical entry flags are armed after independent review. Default invocation prints status without opening a port. An exact token and port are required; wrong tokens and ports are refused before constructing a backend.

The fixed GD16 output directory and entry lock are stage-specific and one-use. The controller checks exact source, package, parent, identity, empty Python RAM, 13 Archive exports, and fresh GDNEXT80/GDBK16=42 screenshots. It creates an independent marker and claim before the writer. An ambiguous writer result retains both and must not be replayed automatically. A successful writer requires NATIVE42 and GDNEXT81 postflight with 13 exports before its boundary certificate is created.

`python tools/validate_gd16_physical_entry_guest.py` exercises a disposable emulator flash copy and refusal paths with both flags armed. This is guest evidence only; USB timing, transfer failures, and calculator behavior remain untested for GD16.

If a physical writer call times out or loses its result screenshot, preserve the entry lock, output, claim, marker, and event log. Do not replay GD16 automatically. Read the block and Archive status, reconcile its exact state and 13 exports, then obtain a separate reviewed recovery decision before another write. An erased target after an ambiguous call does not authorize replay.

## Armed pins

- Stage core SHA-256: `a8985c58f299641e641d7ade8b0b051fe469e1346cb8f486d82091bfbd2d0e2f`.
- GD16 offline controller SHA-256: `dbc0d709c7948cefd4d6b3c3c0f9fec61de92bab5b72b093cac5d94a014b70df`.
- GD16 offline validator SHA-256: `93d5f6598623106e4f89270bca47382d8b1aa78fd9b0448a147e491c16005f87`.
- Enabled guest validator SHA-256: `a0dd81b9b6b293efebc7d50ec577a79b02bdf1dc765f07abc87f921efd2b4cd6`.
- GD16 entry wrapper SHA-256: `428d9b74bedb15a60ebe97105d368785f4861802f89abfaf7446481ebe8861f6`.
- Exact arm token: `GD16-AFTER-GD15-ONE-USE-dbc0d709c7948cef-93d5f6598623106e-a0dd81b9b6b293ef-a8985c58f299641e`.

Hashes above use LF-normalized source bytes.
