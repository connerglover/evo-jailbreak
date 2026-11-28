---
title: Downloaded FlowEVO script trial
sidebar_position: 39
---

# Downloaded FlowEVO script trial

The pinned FlowCE v2.4 source documents the published standard `FlowCE.b84`
as its **steps** build. That profile excludes the script editor but keeps
**File → Run script (→)**. FlowEVO's earlier named-file adapter already
serves the upstream `load_script()` call. This trial adds a host packer for a
plain-text Giac script and verifies the original File menu reads it from the
Evo Archive after a guest USB transfer.

The host [packer](../../tools/pack_flowevo_script.py) compiles an inert MPY
carrier and embeds the script text in a CRC-checked `FEVN` record. The OS
accepts the carrier as a Python module, then stores it under its internal
module type 19. **FlowEVO does not import or execute the MPY carrier**;
`fileBrowser()` lists the embedded filename, `load_script()` reads its text,
and the original `do_run()` passes that text to native Giac. This is a
script file transport for the port, not a new C/ASM app loader.

IDs **900–999** are reserved for downloaded carriers, while files saved by
FlowEVO itself use IDs 0–899. Reusing a downloaded ID replaces that
carrier's OS module, so assign a different ID to each filename. The current
adapter does not detect an occupied ID before the host sends a carrier.

## Reproduce in the emulator

Complete the [XIP scanner prerequisites](xip-scanner-trial.md#reproduce-in-the-emulator)
and build the [named-file image](xip-archive-named-trial.md#reproduce).
Then run:

```powershell
python demo/flowce/validate_xip_archive_script.py .build/flowce/giac-guest-<run-id>
```

The validator writes `2+3` as `SAMPLE.py`, packages it as `FEF9000.8mp2`,
sends it through the guest USB receiver, sends and runs `XIPSCAN.py`, opens
SmartPad, chooses File → Run script, selects `SAMPLE.py`, and checks guest
Archive records and native read counters. It captures the File browser and
result screenshots in the ignored run directory. To package a different
script for this experimental adapter:

```powershell
python tools/pack_flowevo_script.py path/to/MYSCRIPT.py --file-id 901 --output FEF9010.8mp2
```

This packer requires the MPY v5 compiler at the default `.build/mpy-v5-env`
path or an explicit `--mpy-cross` path. The text must be 1–24,576 bytes,
contain no NUL, and use a printable ASCII filename of at most 32 bytes.

## Observed result

The OS 7.1.0.4421 guest USB receiver accepted the 180-byte module, and an
independent parser found `SAMPLE.py`, ID 900, generation 1, exact text
`2+3`, and a matching CRC in flash. The guest File menu listed the script:

![FlowEVO Run script browser listing SAMPLE.py](evidence/flowevo-xip-archive-script-browser.png)

Selecting it increased the native named-file read counter by two, selected
ID 900/generation 1, and displayed **5** through the upstream FlowCE/Giac
answer path:

![FlowEVO script result 5](evidence/flowevo-xip-archive-script-result.png)

The XIP executable remained byte-for-byte unchanged and the emulator
reported zero guest resets. Saving a new `3.xw` session afterward used ID 0,
which verifies that downloaded ID 900 did not shift the guest's saved-file
allocation range. The [checked report](../../demo/flowce/evidence/flowevo-xip-archive-script.json)
records the exact counters and screenshot hashes. The receiver rejected a
directly transferred type 19 record (`DP`); the accepted type 18 module
transport is therefore part of the method.

A later [explicit command trial](xip-script-normal-trial.md) transfers
`normal((X^2-1)/(X-1))` through the same path, traces native `do_run()`,
and displays `X+1` in the emulator. It verifies a second syntax shape but
does not establish arbitrary script compatibility. A further
[multi-line trial](xip-script-multiline-trial.md) checks LF and CRLF statement
sequences plus recovery from one parser error.

## Limits

This run is **emulator-only**. The physical calculator has passed the
330,888-byte bounded allocator probe, while this image requests 330,980
bytes and has not been transferred to hardware. The carrier's USB acceptance
on physical OS 7.1.0.4421, file ID collision behavior, storage pressure,
interrupted transfers, broader scripts and errors, and long-session
stability are unproven. The published steps build has no script editor; a
source-default build with one would be a different parity target. Full
FlowCE v2.4 feature parity and physical release packaging remain open.
