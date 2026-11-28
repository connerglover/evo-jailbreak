---
title: No-key splash checkpoint
sidebar_position: 55
---

# No-key splash checkpoint

The original FlowEVO image and three reduced images showed a first-key RAM
reset on Conner's Evo OS 7.1.0.4421, while their emulator replays returned
normally. All four physical trials still waited for an actual key. This
checkpoint removes that wait from the previously tested `KEYRUN` early-return
image. It is a **fault-isolation package**, not a working FlowEVO release.

At linked address `0x00f1df5a`, the four bytes `2b f0 59 fe` (`BL GetKey`)
become `00 bf 00 bf` (two Thumb NOPs). The next instruction remains the
existing branch to the `restore_session()` return epilogue. The local `key`
variable is not read after the call in this path, so the diagnostic skips
the physical key wait without needing a synthetic key value. It still
renders the splash internally, allocates the same OS work region, returns
from the native body, and runs the existing cleanup. The splash will likely
be too brief to see.

## Emulator result

The [builder](../../demo/flowce/build_no_key_checkpoint.py) verifies the
source carrier hash, exact call bytes, following branch, image alignment,
and 4 KiB scanner limit. The [validator](../../demo/flowce/validate_no_key_checkpoint.py)
provisions a fresh OS, sends the actual
[`GIACNOK.8mp2`](../../deliver/FLOWNOK/GIACNOK.8mp2) and
[`NOKRUN.py`](../../deliver/FLOWNOK/NOKRUN.py) through guest USB, installs
the callback, and opens SmartPad from Home. It injects **no key after that
launch action**. The [trace](../../deliver/FLOWNOK/no-key-trace.log) executes
both NOPs and the early-return branch at the relocated Archive address.
The [result](../../deliver/FLOWNOK/validate.json) records the normal native
Quit marker, allocation count `694 → 695 → 694`, original SmartPad
callback restored, [usual SmartPad pixels](evidence/flowevo-no-key-usual-smartpad.png)
after launch and reopening, and zero AIRCR resets. The active allocation
was sampled at the patched call before the NOPs executed.

```powershell
python demo/flowce/build_no_key_checkpoint.py
python demo/flowce/validate_no_key_checkpoint.py
```

The manifest in `deliver/FLOWNOK/manifest.json` pins the image, module,
and Python installer hashes. The emulator result does **not** predict the
physical result: it still misses the first-key reset in the unpatched
image.

## Optional calculator check after returning home

This has **not** been run on hardware. Another RAM clear is possible. The
steps below are for a later, deliberate check, not a request to run it
tonight.

1. Confirm usual SmartPad opens. In **Mem Management/Delete → Python
   Programs**, remove the older `GIACKEY MPY` only if it is still present;
   leave unrelated files alone.
2. Send `deliver/FLOWNOK/GIACNOK.8mp2` with WebTILP and `NOKRUN.py` as a
   Python program. Run **NOKRUN** once. Expect `NATIVE 42`; if it differs,
   stop before opening SmartPad.
3. Quit Python and open SmartPad. **Do not press a key to dismiss a splash.**
   Wait a few seconds. Report whether usual SmartPad appears on its own,
   the FlowEVO splash remains, an error appears, or the calculator resets.
   If it resets, stop.
4. If usual SmartPad appears, quit and reopen it once, then report whether
   it is still usual SmartPad. Do not reinstall or rerun the checkpoint first.

If this check reaches usual SmartPad, the removed wait or its key/interrupt
path (or the time spent waiting) is implicated. It would not by itself
identify one faulting instruction. A reset without a key would move the
investigation to startup, memory ownership, or callback cleanup that still
runs in this image.
