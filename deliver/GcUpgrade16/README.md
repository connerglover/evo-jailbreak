# GCBOOT migration candidate

Target: TI-84 Evo OS 7.1.0.4421 with the exact 16-record Archive layout in
[manifest.json](manifest.json). Emulator validation is complete; calculator
validation is scheduled for later.

Before any write, the read-only probes must show:

- `ArchiveGcSpan3116.py`: `ARCHIVE 42 0 16 16519824`
- `GcPreflight16.py`: `GCHEAD 42 OK`
- `ArchiveDataHashes.py`: `HASHES 42 0 16 16519824` and
  `EVHAA 35 0xeae2dcc1` (export the temporary `EVHAA` RAM list)

`GC0.py`, `GC1.py`, and `GC2.py` write 1,024-byte pieces of the new record.
`GCH.py` writes its header. `GCR.py` retires the three earlier boot hooks.
Each stage is guarded and must report `NATIVE 42` before the next. The
read-only `GcStageStatus16.py` shows four stage states (`0` erased, `1`
complete, `2` partial or unexpected) and the three old hook status bytes.
Its initial result must be `GCSTAGE 42 0 0 0 0` and `OLD 255 255 255`.
After `GC0`, `GC1`, `GC2`, `GCH`, and `GCR`, the expected four states are
`1000`, `1100`, `1110`, `1111`, and `1111` respectively. The old bytes
stay `255 255 255` until `GCR`, then become `0 0 0`. Stop on any `2` or
unexpected status. The
read-only `GcPostflight16.py` checks the result before any reset or
GarbageCollect. Stop if any output differs from the manifest. The physical
Archive has **not** been rechecked since the reported Apps-menu RAM clear.
