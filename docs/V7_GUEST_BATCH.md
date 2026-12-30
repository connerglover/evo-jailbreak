# V7 guest data-stage batching

`tools/run_resident_v7_guest_batch.py` is a disposable emulator prototype for
the packaged `GD02` through `GD42` data stages. The manifest skips several
stage numbers; `GD43` through `GD47` do not have packaged data writers. This
script has no serial-port or calculator mode. The physical `GD02` installer
remains a separate, manually supervised path.

The batch starts from the pinned post-`GD01` guest flash and journal. It uses
the one-stage `BlockController` for each packaged stage. Before each 256-byte
write, that controller independently runs `GDNEXT` and a source-generated
`GDBKnn` target probe. It records a durable intent before the writer, checks
`NATIVE 42`, then checks the next `GDNEXT`. The batch exports all 13 visible
Archive variables over guest USB before stage two and after **each** stage.
Every export must match the guest's initial bytes. It also checks the signed
images and all persistent flash outside the current 256-byte target. A stage
failure stops the loop; it does not start the next stage.

Run a focused two-stage guest trial:

```powershell
python tools/run_resident_v7_guest_batch.py --through 3
```

The output under `.build/v7-guest-batch-reserve-*/` contains a master journal,
one journal and writer intent per stage, source and poststage USB exports,
screenshots, and `summary.json`. Each guest stage models the operator's manual
deletion of its temporary RAM Python program between phases. This is an
emulator sequencing test; it does not establish a safe RAM threshold or an
unattended hardware installer.

The pinned post-`GD01` flash and parent journal currently live in ignored
`.build/` evidence. Recreate them with the earlier v7 guest stage-one control
before running this script from a fresh checkout.

The pinned guest fixture's `EzDcSave` bytes differ from the physical device's
saved export. Guest export preservation is therefore measured against the
same guest's starting flash. The physical 13-file backup gate remains bound
to its separate hardware evidence.

## Focused guest result

The later two-pass backup gate verifies all 13 visible exports immediately
before each writer and once after postflight. Read-only status and target
probes still check device identity and an empty RAM Python directory. After
the prewrite export, the controller rechecks the five-minute gate and both
saved probe screenshots before it creates the writer intent.

The two-stage run at `.build/v7-guest-batch-reserve-h85rsxrp/summary.json`
completed: `GD02` produced `GDNEXT 67`, and `GD03` produced `GDNEXT 68`.
The batch verified 13 exact USB exports after each stage, five local Archive
checks per stage, and unchanged signed/persistent bytes outside each writer's
256-byte target. The final flash SHA-256 is
`35d834e0e37b8f702b800e387230b71c10d9485f5d7a7ddaa86bfe22ee14504e`.
