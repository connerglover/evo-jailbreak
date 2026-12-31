# GD15 physical entry candidate

This checkpoint prepares one GD15 continuation after the independently reviewed physical GD14 boundary. The two physical entry flags are armed after independent review; no GD15 hardware write has been attempted.

## Pinned boundary

- GD14 boundary SHA-256: `a5d3c08000d9f6de121eb123e76a09de32bfbb2f95419f39405fcd75c213a78c`.
- [The stage-indexed core](../tools/run_v7_data_stage_entry_core.py) supports GD15–GD47 only. Each future stage needs its own reviewed parent hash, source pins, wrapper, and guest controls.
- [The GD15 wrapper](../tools/run_gd15_physical_entry.py) sets `physical_entry_enabled=True` and `physical_writer_enabled=True`. Default invocation prints status without opening a port. An exact arm token and port are required for entry; wrong tokens and ports are refused before constructing a backend.
- Fixed physical output and entry lock are stage-specific and one-use. The controller writes a claim and independent evidence marker before any writer call. A timeout retains both; the controller never retries a writer.

## Disposable evidence

`python tools/validate_gd15_physical_entry_guest.py` passed again with both wrapper flags armed on a disposable emulator flash copy. The guest observed GDNEXT79 and GDBK15=42, performed 13 Archive exports, wrote the 256-byte GD15 block once with NATIVE42, then observed GDNEXT80. It checked that all other persistent bytes and the signed region matched the source fixture. Stale and wrong-status probes stopped before writing. Ambiguous writer and replay were refused with the claim retained. No-port status, wrong token, and wrong port never accessed serial. The physical GD14 boundary, original evidence, and fixed GD15 paths remained unchanged.

## Physical ambiguity boundary

If a physical GD15 writer call times out or loses its result screenshot, preserve the one-use entry lock, output, claim, marker, and event log. Do not re-run GD15 automatically. Read the target with the source-derived block probe and current Archive status, reconcile its exact state and 13 exports, and obtain a separate reviewed recovery decision before any further write. An erased target after an ambiguous call does not by itself authorize replay.

## Armed pins

- Stage core SHA-256: `a8985c58f299641e641d7ade8b0b051fe469e1346cb8f486d82091bfbd2d0e2f`.
- GD15 offline controller SHA-256: `8219059b3b6f10490b05e3be309027b69178bcfeaebda0e193d38a3f5839076f`.
- GD15 offline validator SHA-256: `3e6d8911be08900e198f596662107aa9f4a5857137297bccd1d49fec8e360ac4`.
- Enabled guest validator SHA-256: `861eb63e55cb59d220b1bcfb6940aa05b5878f371cc7993b4501f9e3b811e375`.
- GD15 entry wrapper SHA-256: `50c0b1a826b8cf9349f412a436c515ea9e6c68fcb82240ea7fd6a9fc092bcee2`.
- Exact arm token: `GD15-AFTER-GD14-ONE-USE-8219059b3b6f1049-3e6d8911be08900e-861eb63e55cb59d2-a8985c58f299641e`.

These hashes use LF-normalized source bytes. This is guest evidence. USB timing, transfer failures, and calculator behavior have not been tested for GD15.
