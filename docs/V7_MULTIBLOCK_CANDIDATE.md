# Bounded v7 data-block continuation

`tools/run_resident_v7_multiblock_usb.py` is an offline candidate for a
supervised continuation after the audited physical `GD05` boundary
(`GDNEXT 70`). It pins the saved GD04 and GD05 journals, writer intents,
screenshots, parent chain, package, and device identity before planning
`GD06` onward.
The current physical GD05 boundary hash is
`d10865257849542e9712e96b75a0dbf0c5d9357dcd62e02e568f692393aae0ec`.
The command-line `--port` path refuses before opening USB. Physical writes
remain disabled.

A disposable guest run can group one to four packaged data blocks in a
single process. Each block still uses its own source-generated `GDBKnn`
probe, `GDNEXT` checks, 256-byte writer intent, `NATIVE 42` result, two
13-variable backup gates, and postflight. The runner deletes a temporary
RAM Python program only when the directory contains exactly its expected
name, then confirms the directory is empty. Each step and cleanup has a
durable journal event. An error stops the batch; it never advances to the
next block after an ambiguous writer or postflight mismatch.
Before advancing, it also rechecks the prior block's one-use intent payload
against the package, device identity, and parent journal hash.

The disposable guest bridge checks all 13 Archive records at the two
controller backup boundaries and compares all 13 actual USB exports after
each block. The physical adapter would use its full USB export gate at both
controller boundaries; that grouped physical path has not been run.

```powershell
python tools/run_resident_v7_multiblock_usb.py
python tools/run_resident_v7_multiblock_usb.py --guest-output .build/v7-multiblock-example --guest-through 6
```

The guest fixture and the reviewed physical evidence live under ignored
`.build/`; they must be regenerated or restored before this offline plan
works from a fresh checkout. Guest export preservation uses the guest's
own initial 13-variable USB exports. The physical backup gate remains tied
to the separate saved hardware exports.

The guest replay starts at `GD05` from a post-GD04 fixture, exercising the
transition to `GD06`. The current physical plan starts at `GD06`. A run is
capped at four blocks. It does not
resume an interrupted batch automatically or install header stages. A
future physical mode needs a separately reviewed start boundary, RAM cleanup
behavior on the device, and a recovery procedure for incomplete journals.

The focused disposable run in
`.build/v7-multiblock-guest-gd05-gd06/summary.json` completed GD05 and GD06
with `GDNEXT 70` and `GDNEXT 71`, respectively. All 13 visible guest USB
exports matched the preinstall guest baseline after each block. Each stage
retained one writer intent and had two backup checks; all eight temporary RAM
cleanup boundaries were confirmed. The final guest flash SHA-256 was
`6ddc0793bd3deee5ac47edb2e3c957e7b12e4dcc2d3d426e0573e5a9d30605f5`.

The controls at `.build/v7-multiblock-controls-js87nbot/summary.json`
refused a changed physical-parent hash and a physical port, refused RAM
cleanup with the wrong program name, and simulated an uncertain GD05 writer.
That failure retained its one-use intent and stopped before GD06.
