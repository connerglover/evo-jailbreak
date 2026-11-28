---
title: Full-image launch trial
sidebar_position: 50
---

# Full-image launch trial

This is the first physical launch test of the **diagnostic** 2,025,244-byte
FlowEVO image on OS 7.1.0.4421. It is not a complete FlowCE port. The owner
has already sent the exact `GIACTXT` carrier with WebTILP and reported
`NATIVE 40` from the [read-only alignment check](hardware-xip-alignment-probe.md).
That check found one matching image at an address divisible by four and left
usual SmartPad working. Keep `GIACTXT MPY` installed; do not run it directly.

## Calculator steps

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
   and whether usual SmartPad reopened. If the calculator resets or hangs,
   report that instead of repeating the launch.

`FLOWRUN` is a 332-byte native scanner. It checks the image's 16-byte
signature and full-image FNV-1a hash, rejects duplicate matches,
and installs the SmartPad callback only when the image is found at a
4-byte-aligned address. A second `FLOWRUN` run while the hook is still
installed removes it and is expected to show `NATIVE 97`. Normal FlowEVO
Quit also restores usual SmartPad. The deliverable's install, launch, and
normal Quit paths passed in the emulator; physical launch remains pending.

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
It does not prove that the physical calculator will execute the large image
or remain stable through long sessions. The calculator's WebTILP transfer
and alignment result are physical screen reports, separate from this
emulator instruction trace.
