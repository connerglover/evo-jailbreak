# GD19-bound dual migration dispatch candidate

The audited physical GD19 boundary is SHA-256
`362d364ca6604894b93abd94a476229db555fc11199ad04146e74ebcbf4a342a`.
Its writer hash matches `d:19` in the source-built corrected-content D/E ZIP
(SHA-256 `820810369b5b98cedad31848e047954ce655205349e489bd7f6ea7d282487e77`).
All 39 saved GD19 exports, three for each of 13 variables, match the ZIP's
physical backup hashes. These exports are the authoritative saved **content**
baseline. They do not expose the physical 44-byte Archive record headers.

`tools/plan_v7_gd19_dual_dispatch.py` lists the 65 remaining ZIP stages from
`d:20` through `e:49`. Physical dispatch is hard disabled and the module has
no USB backend. `execute_one_fake` accepts only a fake transport. It checks
the exact built-in `DisposableFakeTransport` type; a duck-typed object or
subclass cannot invoke the writer path. The fake has no port or transfer
method. The controller checks
the audited GD19 certificate, bundle SHA, saved physical backup hashes,
device identity, empty Python RAM, fresh 13-variable exports, prewrite
status and erased target. It creates and fsyncs an independent one-use lock
**beside** the run root before making the stage folder. The parent directory
is flushed, so loss of that stage folder cannot remove the lock with it.
The preflight and claim files are fsynced before the fake writer. It then
checks exact target hash, next status, RAM, and all 13 exports before saving
a result file and separate completion certificate. The planner rereads and
validates the preflight and result files, their hashes in the certificate,
the lock and claim chain, and the expected observations. The next stage needs
an externally supplied review receipt with the certificate, preflight, and
result hashes. A hash-only review is refused. The fake model cannot prove
reviewer independence or authenticity; a physical review procedure must
establish that separately. A partial claim or missing certificate returns
`AMBIGUOUS`; it is never permission to retry. Existing physical stage output
or entry lock also blocks a new claim.

The fake status and target model is eligible only for D data blocks
`d:20`–`d:26` and `d:32`–`d:42`. It does **not** collect the physical
source-derived `GDNEXT`/`GDBK` screenshots, timestamps, program hashes, or
ordered USB events. A physical contract for each block needs those fresh
observations, a source-derived readback or fingerprint of the exact 256-byte
target before and after writing, the full relevant Archive chain and free
pointer, and the existing one-use physical boundary review. The saved user
exports cannot substitute for target readback or prove raw Archive headers.

`tools/validate_v7_gd19_probe_evidence.py` now provides a **read-only**
evidence adapter for those 18 blocks. It rebuilds each GDBK probe from the
pinned D bytes, checks the writer and target hashes against the portable ZIP,
and validates saved GDNEXT/GDBK screenshots with OCR, timestamps, and ordered
USB transfer/run/capture events. It checks all 39 stage exports against the
saved 13-variable physical content baseline and requires a separately pinned
physical certificate hash through the existing reviewed parent chain. The
postwrite GDBK receipt requires result `44` (complete), the source-built probe
hash, event chronology, and the exact parent certificate hash. The adapter
does not itself capture screenshots or export from a calculator.

The saved GD20 physical boundary revalidated at SHA-256
`077118c8cbbc1c948cdc15f4bb594d3632c88f5d6426e0f277375bc6dbbd7fb7`.
Its original stage evidence contains prewrite GDBK `42` and postwrite GDNEXT
`85`, but **no separate postwrite GDBK `44` capture**. It therefore does not
satisfy this stronger readback receipt. A disposable guest postwrite GDBK20
did return `44` and changed no persistent flash; damaged screenshot, duplicate
capture event, and wrong certificate binding were refused. Evidence:
`.build/v7-gd19-readback-guest-o_b8__bq/summary.json`. The guest fixture's
readback was later than its writer, so its test uses a modeled fresh time
boundary and does not establish a physical timely capture. No COM4 was used.

D header-tail, header-magic, and B retirement require separate probes for
the completed 12 KiB D data hash, erased 44-byte header, old B status,
record count, pointer, and one-way activation order. Each E block needs an
erased-target and completed-block readback tied to its source-built writer,
plus verification that D and the three App records stay active. E header
activation needs the complete E payload hash and the resulting Archive
chain. The final GCFIXC runner needs all four module fingerprints and a
source-derived callback/status probe before any GCFIXC write. These contracts
are not implemented here. D activation/retirement and all E stages remain
`UNREVIEWED_GUARD`; physical dispatch stays disabled. An unattended batch
and physical equivalence remain unproved. The planner applies the stage-kind
guard before reading any completion folder or caller review receipt, so a
forged `d:48` certificate cannot authorize later E stages.

`python tools/validate_v7_gd19_dual_dispatch_fake.py` exercised two separate
fake stages with an intervening review pin. It confirmed replay refusal,
durable ambiguous-claim refusal, changed export and stale status refusal
before claim, a sibling lock blocking replay when its stage folder is
missing, hash-only review refusal, tampered result-evidence refusal,
postwriter export drift and wrong target bytes leaving an ambiguous claim,
and rejection of a nonfake transport. Evidence:
`.build/v7-gd19-dual-fake-lizkyuty/summary.json`. The validator traversed all
18 modeled D data stages, then refused a forged completed `d:48` header even
with a caller-supplied review receipt. No COM4 command or
calculator write was used. The [portable guest migration](V7_GD17_TRANSFER_BUNDLE.md)
separately proves the full D/E/follow-up path in a disposable emulator.
