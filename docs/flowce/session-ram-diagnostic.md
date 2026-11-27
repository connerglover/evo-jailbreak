---
title: FlowEVO session RAM diagnostic
sidebar_position: 24
---

# FlowEVO session RAM diagnostic

FlowEVO is a TI-84 Evo port of Tommy Bell's FlowCE, written by Codex under
Conner Glover's supervision. This experiment runs the pinned standard
FlowCE v2.4 `save_console_state_smem()` and
`load_console_state_smem()` functions through the guest SmartPad tile on
Evo OS 7.1.0.4421. It validates the original session format and the File →
Load session UI path in the emulator. The storage adapter is **RAM only**.

## Build and validate

From the repository root, with the sibling `ti84evo-emu` checkout and the
[Phase 3 tools](phase-3.md) installed:

```powershell
python demo/flowce/link_phase3.py --compile-all
$env:EVO_MAIN_RAM_FILE_TRIAL = '1'
$env:EVO_MAIN_RAM_RESTORE_TRIAL = '1'
python demo/flowce/probe_phase3_guest.py --main-direct
Remove-Item Env:EVO_MAIN_RAM_FILE_TRIAL
Remove-Item Env:EVO_MAIN_RAM_RESTORE_TRIAL
python demo/flowce/probe_main_session.py '.build/flowce/giac-guest-XXXX'
python demo/flowce/probe_main_session_load.py '.build/flowce/giac-guest-XXXX'
python demo/flowce/probe_main_quit.py '.build/flowce/giac-guest-XXXX'
```

Replace `XXXX` with the `evidence_dir` printed by the guest probe. The
first command creates the pinned source overlay. The trial switches are
explicit because the large native image uses unowned diagnostic RAM and
address-fixed Archive placement; **do not send it to hardware**.

The adapter recognizes `session.xw` (24,576 bytes maximum) and `FocusUI`
(eight bytes maximum), rejects an oversized or invalid write before changing
either record, and returns a stable pointer to the current bytes. It gives
the original File browser one `session.xw` entry when a record exists.
Unrecognized files, equations, matrices, and OS settings retain diagnostic
placeholder behavior. Quit restores the overwritten RAM, erasing this cache.

## Recorded emulator result

The recorded run is in ignored `.build/flowce/giac-guest-7tg1pl00/`.
`session-summary.json` records six upstream write calls and a 123-byte
`session.xw` record with a 62-byte Giac state, no script, and the history
`1+1`, `2`, `2+3`, `5`, `(2+3)*2`. Its SHA-256 is
`fd6a8adf52cee01bf7590ad90c7da1e32308d26e3b0f78491da39f7a36481186`.
The save is before evaluating the current expression, so the third answer
`10` is in live console RAM but not this record. The pinned writer includes
an empty edit row followed by a zero-length sentinel. The pinned reader
stops at the first zero-length row; the validator records that trailing
row rather than treating it as a second answer.

From the saved guest state, the validator opened FlowEVO's original F5/File
menu, selected [Load session](evidence/flowevo-session-file-menu.png),
selected `session.xw` in the [session browser](evidence/flowevo-session-browser.png),
and pressed Enter. The native trace entered the pinned
`load_console_state_smem()` at `0x00e7efec`; the read count rose from three
to four. Guest RAM then held exactly the five saved history rows, with the
SmartPad callback slot still `0x2009c7a0` and zero AIRCR resets.
`session-load-summary.json` and the screenshots are repeatable evidence.

The same image also passed `probe_main_quit.py`: upstream `kill` reached the
RAM restore marker, SmartPad's normal screen appeared, Y=/Quit reached
Home, and reopening SmartPad reproduced its screen with original callback
slot `0x00674390` and zero AIRCR resets.

## Remaining storage boundary

The firmware contains a guest USB variable transfer path, and previous
physical tests confirmed a desktop client can save a variable. That path is
host initiated. A separate [native Archive writer diagnostic](archive-writer-diagnostic.md)
has now called the OS's storage service from guest native code and retained a
**fixed list** across a fresh emulator boot. Its callable service path is
evidence of a possible persistence adapter, but it has no general record
lifecycle or physical test. The next storage milestone is an app-initiated,
versioned `session.xw` record with readback, replacement, and
interrupted-write recovery. OS-owned RAM allocation also remains unresolved.
This result does not claim FlowEVO session persistence, physical-hardware
safety, or full FlowCE feature parity.

The separate [session Archive transport diagnostic](session-archive-transport.md)
now preserves a sample of this exact record across a fresh emulator boot and
reads it from native code. That sample is embedded in the test writer, so it
does not yet make File → Save persistent.
