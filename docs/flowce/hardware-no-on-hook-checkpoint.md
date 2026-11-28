---
title: First-key ON-hook isolation
sidebar_position: 57
---

# First-key ON-hook isolation

On OS 7.1.0.4421 hardware, the full FlowEVO splash and three reduced
first-key checkpoints reset RAM when a key was pressed. The
[KEYRUN checkpoint](hardware-key-return-checkpoint.md) already returns from
`restore_session()` immediately after `GetKey`; pressing **5** still reset
RAM. The FlowEVO image also replaces a firmware ON-key interrupt callback
while it runs. This diagnostic isolates that second hook.

`NOIRUN` uses the exact `KEYRUN` image with one two-byte Thumb change at
linked address `0x010688b2`: `43 d0` (`beq` into the hook-install write)
becomes `05 e0` (`b` to `0x010688c0`). It leaves the original firmware ON
callback at `0x200102b4` and keeps the splash, direct keypad polling,
first-key wait, early return, OS allocation and cleanup. This is a fault
isolation package, **not** a usable FlowEVO application. Its early return
also skips one temporary filename destructor inherited from `KEYRUN`.

## Emulator result

The [builder](../../demo/flowce/build_no_on_checkpoint.py) pins the source
module hash, patch site, Thumb target and 4 KiB scanner limit. The
[validator](../../demo/flowce/validate_key_return_checkpoint.py) provisions
fresh OS flash, transfers the actual
[`GIACNOI.8mp2`](../../deliver/FLOWNOI/GIACNOI.8mp2) and
[`NOIRUN.py`](../../deliver/FLOWNOI/NOIRUN.py) through guest USB, installs
the SmartPad hook, shows the [FlowEVO splash](evidence/flowevo-no-on-splash.png),
presses **5**, and checks native cleanup and usual SmartPad on reopening.
The [trace](../../deliver/FLOWNOI/no-on-branch-trace.log) executes the
patched branch and its target. The [result](../../deliver/FLOWNOI/validate.json)
records zero guest resets, the OS allocation count `694 → 695 → 694`, and
the firmware ON callback remaining `0x0015f121` before and during the
splash. In the unchanged emulator [KEYRUN control](../../deliver/FLOWKEY/validate.json),
the ON slot during the splash is `0x00f970a9`. Both variants return normally in the emulator; the
emulator therefore still does not reproduce the physical first-key reset.

```powershell
python demo/flowce/build_no_on_checkpoint.py
python demo/flowce/validate_key_return_checkpoint.py `
  --kit deliver/FLOWNOI --expect-no-on-hook `
  --output .build/flowce/no-on-checkpoint
```

The [manifest](../../deliver/FLOWNOI/manifest.json) records the module,
image and installer hashes. This result supports only the emulator and this
supplied firmware image. It does not prove that the ON slot has the same
value or role on the physical calculator, or that skipping it fixes the
physical reset.

## Optional later calculator check

Another **RAM Cleared** is possible. Do this only after restoring any
calculator data you need. The test has **not** run on physical hardware.

1. Check that usual SmartPad opens. If `GIACKEY MPY` remains under
   **Mem Management/Delete → Python Programs**, remove only that module.
2. Send `deliver/FLOWNOI/GIACNOI.8mp2` with WebTILP and `NOIRUN.py` as a
   Python program. Run **NOIRUN** once. It should show `NATIVE 42`.
   If it shows anything else, stop before opening SmartPad.
3. Quit Python, open SmartPad, and check for the FlowEVO splash. Press **5**
   once. Record whether it returns to usual SmartPad or shows **RAM Cleared**.
   If RAM clears, stop; do not run the checkpoint again.
4. If usual SmartPad appears, quit it and reopen it once. Record whether it
   remains usual SmartPad.

A normal return would implicate the ON hook or its interaction with the
keypad interrupt in the earlier hardware failure. A reset would leave the
direct keypad read, callback stack/lifecycle and other hardware differences
open. Neither outcome alone proves an instruction-level root cause.
