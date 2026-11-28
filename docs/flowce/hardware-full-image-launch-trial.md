---
title: Full-image launch trial
sidebar_position: 50
---

# Full-image launch trial

This was the first physical launch test of the **diagnostic** 2,025,244-byte
FlowEVO image on OS 7.1.0.4421. **Do not repeat this trial until the
post-splash RAM reset is diagnosed.** It is not a complete FlowCE port. The owner
has already sent the exact `GIACTXT` carrier with WebTILP and reported
`NATIVE 40` from the [read-only alignment check](hardware-xip-alignment-probe.md).
That check found one matching image at an address divisible by four and left
usual SmartPad working. Keep `GIACTXT MPY` installed; do not run it directly.

## Calculator steps used

1. Confirm **usual SmartPad** still opens. Leave `GIACTXT MPY` in memory.
   Send only [`FLOWRUN.py`](../../deliver/FLOWRUN/FLOWRUN.py) as a Python
   program. There is no need to resend the 2 MB module.
2. Run **FLOWRUN** in the Python app. Expect **`NATIVE 42`**. If it shows
   another number or an error, stop and report the exact screen; do not open
   SmartPad for this trial.
3. Quit Python and open **SmartPad**. Expect the **FlowEVO** splash screen.
   If the screen differs, stop and report what it shows.
4. Press any key to enter FlowEVO. For this first check, simply inspect the
   home/editor screen, then press **2nd + Y=** to quit FlowEVO. The usual
   SmartPad screen should return. Press **Y= / Quit** to return Home, then
   reopen **SmartPad**. Expect its usual screen again.
5. Report the install number, splash and home/editor result, Quit result,
   and whether usual SmartPad reopened. The actual test stopped at a RAM
   reset before the home/editor screen.

`FLOWRUN` is a 332-byte native scanner. It checks the image's 16-byte
signature and full-image FNV-1a hash, rejects duplicate matches,
and installs the SmartPad callback only when the image is found at a
4-byte-aligned address. A second `FLOWRUN` run **before** opening SmartPad
was seen to return `NATIVE 0` in the emulator, leaving the hook installed;
it is not a prelaunch uninstaller. Normal FlowEVO Quit restored usual
SmartPad in the emulator, but the hardware test reset before reaching Quit.

## Build and emulator validation

From the repository root, after building the OS-owned XIP image used by the
[transfer kit](hardware-xip-transfer-probe.md):

```powershell
python demo/flowce/build_flowevo_hardware_launcher.py `
  .build/flowce/giac-guest-<run-id>
python demo/flowce/validate_flowevo_hardware_launcher.py `
  .build/flowce/giac-guest-<run-id>
```

The builder checks the archived carrier and image SHA-256 values, compiles
the scanner, and requires byte-for-byte identity with the scanner that
already launched this image in the guest. The [manifest](../../deliver/FLOWRUN/manifest.json)
pins both hashes. The validator provisions a fresh OS, sends the **actual
deliverable** carrier and Python program through guest USB, installs the
hook, traces the original `main1` Thumb entry at `0x00e4dd30`
([trace](../../deliver/FLOWRUN/native-entry.log)), captures the
[install screen](evidence/flowevo-flowrun-install.png) and
[splash](evidence/flowevo-flowrun-splash.png), then uses normal Quit and
reopens [usual SmartPad](evidence/flowevo-flowrun-reopen.png). The
[validation record](../../deliver/FLOWRUN/validate.json) shows no guest reset
and the OS allocation returning from one active handle to its baseline.

The emulator run used the supplied firmware and a guest-facing USB path.
The calculator's WebTILP transfer and alignment result are physical screen
reports, separate from this emulator instruction trace.

## Physical result and emulator mismatch

On 2026-11-28, the owner reported an initial `NATIVE 0` from `FLOWRUN` and
then saw the FlowEVO splash from SmartPad. The reason for that first result
is unresolved. On a repeat run, `FLOWRUN` showed **`NATIVE 42`**, and
SmartPad again showed the splash. Pressing **5** then produced a black screen,
the TI startup screen, and **`TI-84 Evo; 7.1.0.4421; RAM Cleared; PRESS ANY
KEY`**. The owner first recalled a cos key with the same reset behavior.
After the reset, SmartPad opened normally and the PRGM Python program list
was empty. The owner subsequently found `GIACTXT MPY` still listed in
**Mem Management/Delete → Python Programs**. This records different outcomes
for the Python launcher and the archived native carrier.

This establishes physical entry into the large native image far enough to
render its splash. It does **not** establish a working editor or normal Quit
on hardware. The [emulator correspondence log](emulator-correspondence.md)
records the divergent first-key behavior. Three subsequent
[isolation checkpoints](hardware-key-return-checkpoint.md) also reset RAM
on hardware; none identified the exact fault.

The [first-key replay](../../demo/flowce/validate_flowevo_splash_keys.py)
starts from the same image at its splash screen and presses cos and 5 in
separate emulator states. Both reached the
[editor screen](evidence/flowevo-first-key-emulator-editor.png) with zero
guest resets and identical reviewed pixels. Its
[result](../../demo/flowce/evidence/flowevo-first-key-mismatch.json) records
the image hash and screen hashes. A new 5-key trace enters the supplied
firmware's [matrix IRQ 13 handler](../../demo/flowce/evidence/flowevo-first-key-matrix-irq13.log)
12 times and never enters its [ON IRQ 0 handler](../../demo/flowce/evidence/flowevo-first-key-on-irq0.log).
The emulator therefore does execute the firmware's matrix interrupt path
during this replay. The 12 entries depend on the emulator's unmeasured 1 ms
scan period and do not establish the calculator's interrupt timing. The
category 0 descriptor header remains `0x200f21e8` across the key, with its
owned data at `0x200f21f0`; this checks address stability in the emulator,
not on the physical unit. Reproduce with:

```powershell
python demo/flowce/validate_flowevo_splash_keys.py `
  .build/flowce/giac-guest-<run-id>
```

The reset cause is **not yet known**. A bounded 431,044-byte OS allocation
had passed on hardware, but that test did not exercise the splash exit,
editor drawing, keypad polling, or sustained FlowEVO runtime. Do not infer
which of those paths failed from the reset screen alone.
The [splash-exit isolation kit](hardware-splash-exit-isolation.md) changes one
call. It reached the same physical reset. Later checkpoints skipped editor
startup and then almost all post-key session work, with the same result.
