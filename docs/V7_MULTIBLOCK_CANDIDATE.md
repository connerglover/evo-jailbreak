# Bounded v7 data-block continuation

`tools/run_resident_v7_multiblock_usb.py` is an offline candidate for a
supervised continuation after the audited physical `GD07` boundary
(`GDNEXT 72`). It pins the saved GD04 through GD07 journals, writer intents,
screenshots, parent chain, package, and device identity before planning
`GD08` onward.
The current physical GD07 boundary hash is
`ac489b7dde2738752938ecb87256f7a430fa4057f71d0b003dea91e83b756c48`.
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
python tools/run_resident_v7_multiblock_usb.py --guest-output .build/v7-multiblock-example --guest-through 8
```

The guest fixture and the reviewed physical evidence live under ignored
`.build/`; they must be regenerated or restored before this offline plan
works from a fresh checkout. Guest export preservation uses the guest's
own initial 13-variable USB exports. The physical backup gate remains tied
to the separate saved hardware exports.

The guest replay starts at `GD07` from a post-GD06 fixture. The current
physical plan starts at `GD08`. A run is capped at four blocks. It does
not resume an interrupted batch automatically or install header stages. A
future physical mode needs RAM cleanup behavior on the device and a recovery
procedure for incomplete journals.

The GD07-to-GD08 disposable replay in
`.build/v7-multiblock-guest-gd07-gd08/summary.json` reached `GDNEXT 72` and
`GDNEXT 73`. Both stages retained one writer intent, passed two 13-record
backup gates, and matched all 13 USB exports after each block. Eight exact-name
RAM cleanup boundaries were confirmed. The final guest flash SHA-256 was
`262bcb028ce87d65207171c10d039446e9015d987e794f305a6407ee67bf244a`.

The earlier focused disposable run in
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

The newer controls at `.build/v7-multiblock-controls-p308lu5m/summary.json`
replayed an uncertain GD07 writer. Its intent remained, GD08 did not start,
and physical USB was not opened.

## Read-only RAM cleanup trial

`tools/run_resident_v7_cleanup_trial_usb.py` is a separate, read-only-only
trial pinned to the audited physical GD07 journal. It transfers and runs the
packaged `GDNEXT.py`, requires `GDNEXT 72`, and deletes only the exact RAM
Python name `GDNEXT`. It checks the complete device directory and identity
before and after deletion, saves the screenshot and a one-use journal, and
refuses to reuse the journal directory. It contains no data-block writer path.
The physical trial returned `GDNEXT 72`, deleted only its temporary RAM
program, and restored the original directory. Its six-event journal ends at
`f115e5df6f9f940436a20252ea758d6658b3732b87aef1585274ac530b634cff`
under `.build/usb-control/v7-gd07-cleanup-trial-2026-12-30-a/`. The grouped
physical writer remains disabled. Guest/fake controls are in
`tools/validate_resident_v7_cleanup_trial_guest.py`.
The disposable guest trial in `.build/v7-cleanup-trial-wthot1xn/summary.json`
read `GDNEXT 72`, removed only its RAM program, and left the persistent and
signed flash ranges unchanged. Fake controls refused a wrong RAM name, an
extra RAM entry, and a repeated trial directory before deletion or replay.

```powershell
python tools/run_resident_v7_cleanup_trial_usb.py
# Example for a fresh, separately reviewed device and journal:
python tools/run_resident_v7_cleanup_trial_usb.py --trial-cleanup --port COM4 --journal-dir .build/usb-control/v7-cleanup-trial-unique
```

If transfer, screen capture, status, or deletion is ambiguous, the command
stops and leaves its journal and any RAM program for review. It does not
retry a transfer or deletion.
