# GD15 physical entry candidate

This checkpoint prepares one GD15 continuation after the independently reviewed physical GD14 boundary. It does not enable a calculator write.

## Pinned boundary

- GD14 boundary SHA-256: `a5d3c08000d9f6de121eb123e76a09de32bfbb2f95419f39405fcd75c213a78c`.
- [The stage-indexed core](../tools/run_v7_data_stage_entry_core.py) supports GD15–GD47 only. Each future stage needs its own reviewed parent hash, source pins, wrapper, and guest controls.
- [The GD15 wrapper](../tools/run_gd15_physical_entry.py) keeps `physical_entry_enabled=False` and `physical_writer_enabled=False`. Default invocation prints status without opening a port. A physical call is refused before constructing a backend.
- Fixed physical output and entry lock are stage-specific and one-use. The controller writes a claim and independent evidence marker before any writer call. A timeout retains both; the controller never retries a writer.

## Disposable evidence

`python tools/validate_gd15_physical_entry_guest.py` passed on a disposable emulator flash copy. The guest observed GDNEXT79 and GDBK15=42, performed 13 Archive exports, wrote the 256-byte GD15 block once with NATIVE42, then observed GDNEXT80. It checked that all other persistent bytes and the signed region matched the source fixture. Stale and wrong-status probes stopped before writing. Ambiguous writer, replay, wrong token, and physical CLI attempts were refused. The physical GD14 boundary, original evidence, and fixed GD15 paths remained unchanged.

This is guest evidence. USB timing, transfer failures, and calculator behavior have not been tested for GD15. Physical use requires an independent review of the source pins, stage core, one-use protocol, and guest evidence before any change to the two disabled flags.
