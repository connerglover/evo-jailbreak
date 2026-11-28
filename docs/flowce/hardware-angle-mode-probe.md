---
title: Angle mode calculator test
sidebar_position: 46
---

# Angle mode calculator test

The [ready kit](../../deliver/OSANGLE/manifest.json) checks whether the
three Evo OS angle indicators found in the emulator have the same meaning
on a **TI-84 Evo running OS 7.1.0.4421**. It installs a **300-byte native
SmartPad callback** through the existing Python loader. The callback reads
the three indicator bytes and records a number. It does not install or run
the large FlowEVO image, change the OS angle setting, or allocate Giac RAM.

## Calculator steps

1. Open SmartPad and confirm its usual screen. If an earlier EV2LOAD hook
   is active, run that earlier EV2LOAD once to restore usual SmartPad before
   replacing its files. In TI Connect Evo, remove the old `EV2DATA`,
   `EV2CODE`, and `EV2LOAD` files.
2. Send `deliver/OSANGLE/EV2DATA.8mp2` and `EV2CODE.8mp2` as modules, and
   `EV2LOAD.py` as a Python program. Record your current Calculator angle
   mode so you can restore it at the end.
3. In Calculator **MODE**, select **RADIAN**. Return Home. Run **EV2LOAD**
   in Python: expect **`NATIVE 42`**. Quit Python, open SmartPad, confirm its
   usual screen, and quit SmartPad. Run **EV2LOAD** again: expect
   **`NATIVE 91`**. Confirm usual SmartPad once more.
4. Set Calculator MODE to **DEGREE** and repeat the install, SmartPad, and
   removal sequence with the **same files**. Expect **`NATIVE 42`**, usual
   SmartPad, **`NATIVE 92`**, usual SmartPad.
5. Set Calculator MODE to **GRADIAN** and repeat. Expect **`NATIVE 42`**,
   usual SmartPad, **`NATIVE 93`**, usual SmartPad.
6. Restore your original Calculator angle mode.

Report the two numbers and both SmartPad results for each mode. If any
step differs, stop and report the exact screen before replacing files.
If the calculator is responsive after an unexpected SmartPad result, run
EV2LOAD again to remove its hook. `NATIVE 94` means the callback found
conflicting or unrecognized indicator bytes; `NATIVE 1` means the loader
rejected a precondition.

## Build and emulator validation

From the repository root with the pinned OS bundle, Arm GNU Toolchain,
Python, and sibling emulator checkout:

```powershell
python demo/flowce/build_phase2.py `
  --output .build/flowce/angle-mode-kit `
  --sample-source demo/flowce/phase2_angle_mode_probe.cc `
  --angle-mode-probe
python demo/flowce/validate_angle_mode_callback.py
```

The [manifest](../../deliver/OSANGLE/manifest.json) records SHA-256 hashes
for the three exact delivery files. The
[emulator report](../../demo/flowce/evidence/flowevo-angle-callback.json)
records guest USB delivery, native callback trace, all three indicator
patterns, marker values, original SmartPad restoration, and zero resets.
The cleanup screens show what to expect:

![Radian probe: NATIVE 91](evidence/flowevo-angle-probe-radian.png)

![Degree probe: NATIVE 92](evidence/flowevo-angle-probe-degree.png)

![Gradian probe: NATIVE 93](evidence/flowevo-angle-probe-gradian.png)

## What a physical pass would establish

A pass would corroborate the three private RAM indicators on this OS
version and this short callback's install/cleanup cycle. It would not prove
the full 2 MB Archive transfer, 331,012-byte Giac allocation, long-running
SmartPad takeover, trigonometric math, session persistence, or 1:1 FlowCE
behavior on the physical calculator. Those remain separate tests.
