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

## One-stage guest controller

`tools/run_resident_v7_next_guest.py` accepts only packaged data stages GD02
onward and a disposable guest adapter. It binds each stage to the preceding
stage's journal hash and `GDNEXT` screenshot, then requires separate
`preflight`, `safety`, `write`, and `postflight` calls. Every call rechecks the
guest identity, the visible backup gate, and empty RAM Python directory. The
read-only screens must be intact and at most five minutes old before the
writer. A durable `GDnn-writer-intent.json` file is created before transfer;
its presence blocks replay even if the per-stage journal is lost. Each call
stops for manual RAM-program cleanup. There is no serial-port argument or
physical mode.

`python tools/validate_resident_v7_next_guest.py` drove the real guest key
and USB path for GD02 and GD03. Their postflight statuses were `GDNEXT 67`
and `GDNEXT 68`, and only the intended persistent 256-byte block changed in
each run. An incompatible GD02 target stopped at the safety probe before a
writer call. A simulated ambiguous transfer could not replay after its
journal was recreated. Evidence is under ignored
`.build/v7-next-guest-6el7e3xs/summary.json`.

Only GD02 and GD03 were exercised through the controller. Other packaged data
stages still need focused guest validation before physical use; header and
retirement stages are outside this controller.

The follow-up guard audit now checks the preceding journal's package and
device binding, exact prior stage program hash, single writer result, and
saved `NATIVE 42` screen before accepting its boundary. The supplied block
probe is independently rebuilt from the pinned v7 bytes at controller
construction and compared byte for byte, including target address and full
prefix fingerprint. Ten internally rehashed or forged negative controls were
refused; see ignored `.build/v7-next-guards-g7bikryc/summary.json`.

Before any physical GD02+ path, restrict and pin the actual parent hardware
journal location/hash, and exercise later data indices on disposable guests.
This controller still has no physical mode.
