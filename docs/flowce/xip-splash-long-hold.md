---
title: One-second first-key hold diagnostic
sidebar_position: 57
---

# One-second first-key hold diagnostic

Earlier 2,025,244-byte full-image variants showed the FlowEVO splash on the
owner's TI-84 Evo, then cleared RAM when the first key was pressed. The
emulator accepts a normal 50 ms key tap. This diagnostic tests whether a
longer key hold alone changes the result in the current 2,027,008-byte,
OS-owned-memory image. **That current image has not been run on hardware.**

## Reproduce

Use a validated 200,000-byte-heap XIP scanner run that saved
`startup-progress-0.state` and its matching
`main-direct-before-first.flash`. The [owned XIP build instructions](xip-on-interrupt-trial.md#reproduce)
produce this run. From the repository root:

```powershell
python demo/flowce/validate_xip_splash_long_hold.py .build/FlowCE/giac-guest-<run-id>
```

The script checks the image SHA-256, copies the matching flash, holds **5**
for 1,000 ms of guest time, releases it, and waits another 300 ms. It sets
guest write watchpoints on the category 0 allocation descriptor slot at
`0x2009b21c` and the SmartPad launcher slot at `0x200a75e0`. A write stops
the run and fails the check. The saved state, guest log, screenshot, memory
reads, and JSON summary stay under ignored `.build/flowce/splash-hold-*/`.

## Result and limit

The run reached the [editor](evidence/flowevo-splash-long-hold-editor.png)
with zero guest-requested resets. The original `GetKey` path returned one
key. Neither watched slot was written; the category 0 header remained
`0x200f21e8`, and the SmartPad slot remained `0x2009c7a0`. The executable
Archive image was byte-exact afterward. The
[recorded result](../../demo/flowce/evidence/flowevo-splash-long-hold.json)
names the image hash and reviewed editor pixel hash.

This rules out a one-second hold as a sufficient trigger **in this emulator
run**. It does not identify why the earlier physical variants clear RAM.
Those variants and this image are different builds, the emulator's 1 ms
matrix scan interval has not been measured on the calculator, and the
calculator's memory state and interrupt timing may differ. The prepared
[no-key checkpoint](hardware-no-key-checkpoint.md) remains the direct way to
separate the key wait from post-launch work on hardware when testing resumes.
