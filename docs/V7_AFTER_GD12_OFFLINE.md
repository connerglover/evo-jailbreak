# Data blocks after GD12

`tools/run_v7_after_gd12_offline.py` is a stage-indexed continuation for
packaged GD13–GD47 data blocks. Its physical flag is **false**, and it has no
port or writer CLI. It processes one index at a time and requires the exact
reviewed certificate from the preceding block. The only pinned predecessor
today is the physical GD12 boundary, SHA-256
`55f3d4a94f7dcae6860443856be7d5e40f5f809afd9dbf7e689674a04782be39`.
GD14 refuses until a distinct GD13 certificate is reviewed and its hash is
added to the pin map. Later blocks follow the same rule; this does not
authorize a chain of unattended writes.

For each index, the runner reads the v7 manifest, verifies the packaged
writer, and independently regenerates the matching `GDBKnn` probe from
the pinned GCFIXD data. The probe must already exist in its own `.build`
directory; for GD13, generate it with
`python tools/build_resident_v7_block_probe.py 13 .build/v7-next-block-probe-13-offline`.
GD13's probe SHA-256 is
`06c0c3e4fa2d0396f282289c86301f8fb0eef60b1e8f4f74b97dfeb802608735`;
its writer SHA-256 is
`ec564f2b39a2117f3a6330aafe3e1d6e65ab93085291bc86007a436c9c348d5d`.

The offline runner requires the same device identity and package as its
predecessor, a 13-export Archive check, fresh `GDNEXT (index + 64)` and
`GDBKnn 42` screens with matching transfer/run/capture events, RAM cleanup,
and another 13-export and identity check. It creates a separate one-use
marker and claim with exclusive creation and flushing **before** calling
the writer. An ambiguous result leaves the claim and output directory in
place. A completed stage needs `NATIVE 42`, `GDNEXT (index + 65)`, final
13-export and parent checks, and a distinct boundary certificate. A new
stage may use that certificate only after its hash is separately pinned.

`python tools/validate_v7_after_gd12_offline.py` ran the concrete adapter
against disposable post-GD12 guest flash. GD13 returned `GDNEXT 77`,
`GDBK13 42`, `NATIVE 42`, and `GDNEXT 78`. Exactly the GD13 256-byte target
changed; the signed region and physical GD12/GD11 evidence were unchanged.
Fake controls refused wrong status, block, backup count, changed backup,
identity, stale probe, output replay, and unreviewed GD14. A simulated
ambiguous writer kept the GD13 claim and produced no completion certificate.
The guest models device info, the 13-export check, and RAM deletion; it
does not establish physical serial timing or hardware GD13 behavior.

Before any physical stage, review the new generic controller and its fixed
parent pin, independently recheck current Archive exports and the read-only
status/block probes, and define an explicit one-use USB entry and ambiguity
reconciliation path. Do not use this offline command on COM4.
