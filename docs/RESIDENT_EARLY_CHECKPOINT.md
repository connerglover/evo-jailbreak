# Early-checkpoint reset boundary

The current 12 KiB GCFIXD first-Home callback runs its grouped GCFIXC
installer only when the boot selector finds the expected EVCKPA checkpoint.
Without that record, an unexpected Reset RAM before the final checkpoint
cannot start the installer from Home.

`python tools/probe_resident_early_checkpoint.py` tested the tempting order
`EVCKPA`, then `EVSA`–`EVSD` on disposable OS 7.1.0.4421 emulator flash.
After EVCKPA and EVSA transferred, Reset RAM returned to Home normally. The
resident callback wrote 967 non-erased bytes into an unheaded 6,144-byte
staging span at `16485880..16492024`, then stopped because EVSB was absent.
That span lies inside EVSB's next Archive allocation. The EVSB USB transfer
returned `Remote("FL")` and left a retired EVSB record. All 967 staged bytes
remained; GCFIXD, EVCKPA, EVSA, and the signed images were unchanged. The
negative control is reproducible and asserted in
`.build/resident-early-checkpoint-8j0bteou/summary.json`.

Simply moving the final checkpoint earlier is unsafe. A recovery design
needs a durable intent marker **and** a resident preflight that refuses all
stage writes until every required module is present and verified, or a
headed staging record that cannot overlap later transfers. This experiment
does not rule out those designs. It is emulator evidence only; no calculator
data was changed.
