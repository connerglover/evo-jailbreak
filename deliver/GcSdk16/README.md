# GCBOOT runner migration candidate

Target: TI-84 Evo OS 7.1.0.4421 with the exact 16-record Archive layout in
[manifest.json](manifest.json). Guest installation, two guest GarbageCollect
cycles, OS Reset RAM, read-only probes, and refusal/resume guards passed in
the emulator. The revised App information callback also opened the Apps list
before and after guest GarbageCollect without a RAM reset. A fresh physical preflight and owner backup review are required
before calculator-side installation.

The six stages also installed on a disposable emulator image reconstructed
from the calculator's ten saved user exports. Its first twelve header
fingerprints and all sixteen payload hashes matched prior read-only hardware
reports. The second cycle followed a guest USB deletion of one exported image.
Both guest GarbageCollect cycles preserved the remaining active records and
signed images; the Apps list and selected/idle icon still worked afterward.
See `docs/HARDWARE.md` for evidence and the reconstruction limits.

The read-only preflight scripts must show:

- `ArchiveGcSdkSpan4140.py`: `ARCHIVE 42 0 16 16519824`
- `GcPreflight16.py`: `GCHEAD 42 OK`
- `ArchiveDataHashes.py`: `HASHES 42 0 16 16519824` and
  `EVHAA 35 0xeae2dcc1` (export the temporary RAM list)
- `GcSdkStageStatus16.py`: `GCSTAGE 42 0 0 0 0 0` and `OLD 255 255 255`

`GC0.py` through `GC3.py` write four 1,024-byte data blocks. `GCH.py`
writes the 44-byte header. `GCR.py` retires the three earlier boot hooks.
Every write stage must return `NATIVE 42`. After each, the read-only stage
probe should advance one position from `0` to `1`; no `2` is expected. The
old hook bytes remain `255 255 255` until `GCR`, then read `0 0 0`.
`GcSdkPostflight16.py` must then print
`GCPOST 42 OK 0xbc55a030 0 0 0` before any Reset RAM or GarbageCollect.

The installed tile keeps EvoColor as a fallback. When an archived `#EVOP1`
carrier is present, it runs the newest valid program. Use the builder and
examples in [sdk/README.md](../../sdk/README.md). Program transfer and
Archive deletion are tested separately from the migration stages.
