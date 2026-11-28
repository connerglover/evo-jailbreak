---
title: Full-image Archive transfer check
sidebar_position: 42
---

# Full-image Archive transfer check

The [FLOWXFER kit](../../deliver/FLOWXFER/manifest.json) checks whether the
calculator can receive and retain the **2,025,244-byte** FlowEVO native image
in an archived module. Its 176-byte Thumb checker scans the mapped Archive
at byte boundaries, compares a 16-byte signature, and hashes every image byte. It returns
`NATIVE 42` when one exact image is found, `NATIVE 1` when none is found, or
`NATIVE 2` when more than one match is found. The checker does not launch
FlowEVO or change the SmartPad callback.

The image is the 200 KB-heap diagnostic that completed `factor(X^99−1)` and
normal Quit **in the emulator**. The bounded 431,044-byte OS allocation needed
by that image passed on hardware by the owner's report. Those results do not
prove that the whole image can be transferred, executed, or kept stable on
physical hardware. This kit measures the transfer prerequisite alone.

## Calculator steps

1. Confirm OS **7.1.0.4421**. Send
   `deliver/FLOWXFER/GIACTXT.8mp2` as a module. It is **2,025,399 bytes**.
   On the owner's calculator, TI Connect Evo reported this file as invalid;
   WebTILP transferred it without a warning.
2. Send `deliver/FLOWXFER/XIPCHK.py` as a Python program.
3. Run **XIPCHK** in the Python app. Record the exact `NATIVE` result.
   `NATIVE 42` means the checker read and hashed the full image. If the module
   is rejected or the result differs, record the exact transfer error or
   screen and stop there.
4. Open SmartPad only if the calculator is responsive; it should still be its
   usual screen. The checker does not install a hook.

You can remove `GIACTXT` and `XIPCHK` after the check. They are separate from
the prior `EV2DATA`, `EV2CODE`, and `EV2LOAD` allocator probe files.

## Build and emulator evidence

From the repository root, build the [owned XIP image](xip-on-interrupt-trial.md#reproduce)
with `$env:EVO_MAIN_HEAP_BYTES_TRIAL='200000'` and without
`EVO_MAIN_OOM_TRIAL`. Validate the factorization with
`validate_xip_factor_stress.py`, then build and replay this kit:

```powershell
python demo/flowce/validate_xip_factor_stress.py `
  .build/flowce/giac-guest-<run-id>
python demo/flowce/build_xip_transfer_probe.py `
  .build/flowce/giac-guest-<run-id> `
  --output .build/flowce/xip-transfer-kit
python demo/flowce/validate_xip_transfer_probe.py `
  .build/flowce/xip-transfer-kit
```

The validator provisions the supplied OS bundle three times. Through guest
USB it sends the full module and Python checker for the positive run, only
the checker for the negative run, then a deliberately byte-shifted module
and the checker. The positive flash contains one byte-exact image at Archive
offset **14,751,912**; the shifted one is at **14,751,913**. All three runs
had zero guest resets.
The [validation record](../../deliver/FLOWXFER/validate.json) contains the
file hashes and screenshot hashes. The visually reviewed screens show
[`NATIVE 42`](evidence/flowevo-xip-transfer-present.png) and
[`NATIVE 1`](evidence/flowevo-xip-transfer-missing.png), and
[`NATIVE 42` at the shifted address](evidence/flowevo-xip-transfer-unaligned.png).

The module transfer and Archive mapping are established in this emulator run.
The owner's initial statement that this check followed its expected sequence
was clarified later: the module had **not** been installed then. TI Connect
Evo called the 2 MB module invalid. The owner subsequently sent the same
module with WebTILP and ran the separate
[alignment checker](hardware-xip-alignment-probe.md), which reported
`NATIVE 40` and left usual SmartPad working. That checker also scans and
hashes the full image. There is no confirmed physical `XIPCHK` result.
The full image has not yet executed on hardware.

The next read-only [alignment check](hardware-xip-alignment-probe.md) reports
the physical Archive address modulo 4, which the current guest-side launcher
requires before it can use this transferred image.
