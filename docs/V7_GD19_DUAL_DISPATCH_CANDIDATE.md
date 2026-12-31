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
the audited GD19 certificate, bundle SHA, saved physical backup hashes,
device identity, empty Python RAM, fresh 13-variable exports, prewrite
status and erased target. It makes an exclusive stage lock and fsynced claim
before handing the exact packaged writer to the fake. It then checks exact
target hash, next status, RAM, and all 13 exports before writing a separate
completion certificate. The caller must supply that certificate's independently
reviewed SHA-256 before another stage is eligible. A partial claim or missing
certificate returns `AMBIGUOUS`; it is never interpreted as permission to
retry. Existing physical stage output or entry lock also blocks a new claim.

The status and target probe contract is reviewed only for D data blocks
`d:20`–`d:26` and `d:32`–`d:42`, using the established `GDNEXT` and `GDBK`
sequence. D header activation/old-record retirement and all E stages remain
`UNREVIEWED_GUARD` in this planner. A later physical implementation needs
source-derived probes and independently reviewed boundaries for those stages,
plus transfer failure reconciliation. This candidate cannot run an unattended
batch or establish physical Archive equivalence from the guest's raw headers.

`python tools/validate_v7_gd19_dual_dispatch_fake.py` exercised two separate
fake stages with an intervening review pin. It confirmed replay refusal,
durable ambiguous-claim refusal, changed export and stale status refusal
before claim, postwriter export drift and wrong target bytes leaving an
ambiguous claim, and rejection of a nonfake transport. Evidence:
`.build/v7-gd19-dual-fake-pt28661o/summary.json`. No COM4 command or
calculator write was used. The [portable guest migration](V7_GD17_TRANSFER_BUNDLE.md)
separately proves the full D/E/follow-up path in a disposable emulator.
