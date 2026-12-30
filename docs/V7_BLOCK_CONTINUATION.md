# V7 data-block continuation research

`tools/build_resident_v7_block_probe.py` generates a read-only `GDBKnn.py`
probe for each packaged data stage from GD02 onward. It derives the target
address, preceding data prefix, and intended 256-byte block from the verified
v7 manifest and `GCFIXD.data.bin`. The generated program checks the pinned
OS words, hashes the whole completed data prefix, and classifies the target:

| Result | Meaning |
| --- | --- |
| `GDBLOCK 42` | Target erased |
| `GDBLOCK 43` | Compatible partial target |
| `GDBLOCK 44` | Target complete |
| `GDBLOCK 45` | Earlier data differs |
| `GDBLOCK 46` | Target contains incompatible bits |
| `GDBLOCK 47` | OS guard differs |

The GD02 probe is reproducible: two builds produced SHA-256
`487b46855920c269c48ea78e75ff70f1e4caba13300f0726d625bd7512937cf4`.
Disposable guest controls returned 42, 43, 44, 45, and 46 for their matching
fixtures without changing persistent flash. Evidence is in ignored
`.build/v7-block-probe-hshnsbbt/summary.json`.

This probe is separate from the pinned v7 ZIP and has **no physical USB mode**.
GD02 and later stages have not run on the calculator.
