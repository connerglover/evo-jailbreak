---
title: Full-image Archive alignment check
sidebar_position: 48
---

# Full-image Archive alignment check

The [full-image transfer check](hardware-xip-transfer-probe.md) succeeded on
the owner's OS 7.1.0.4421 calculator by their report. It proved the image
was found and hashed, but did not report its Archive address. The current
guest-side launcher scanner only accepts a **4-byte-aligned** image address.
This read-only follow-up determines whether the physically transferred
image meets that requirement before attempting to install a SmartPad hook.

The 180-byte native checker in
[`XIPALN.py`](../../deliver/FLOWALIGN/XIPALN.py) scans for the same
2,025,244-byte image as `XIPCHK`, checks its signature and FNV-1a hash,
rejects missing or duplicate matches, and returns the matched address
modulo 4. It does not execute the image or write the SmartPad callback.

## Calculator steps

1. If `GIACTXT` from the earlier FLOWXFER test is still listed in Archive,
   leave it there. Otherwise send the **same**
   [`GIACTXT.8mp2`](../../deliver/FLOWXFER/GIACTXT.8mp2) module through
   TI Connect Evo. Do not send a second copy while one is already listed.
2. Send [`XIPALN.py`](../../deliver/FLOWALIGN/XIPALN.py) as a Python
   program, then run **XIPALN** in the Python app.
3. Record the exact `NATIVE` number. `NATIVE 40` means the image starts at
   address mod 4 = 0. `NATIVE 41`, `42`, or `43` means mod 4 = 1, 2, or 3.
   `NATIVE 1` means the image was not found; `NATIVE 2` means more than one
   matching image was found. If transfer or Python reports another error,
   record it and stop.
4. If the calculator is responsive, open SmartPad. It should show its usual
   screen. The checker does not install FlowEVO.

If TI Connect Evo calls `GIACTXT.8mp2` invalid while importing it again,
first check whether `GIACTXT` is already listed in Archive from the successful
`XIPCHK` test. If it is, skip that import and send only `XIPALN.py`. The
repository's module is 2,025,399 bytes with SHA-256
`94ea72fd4a9827d0bd97354be5f697a7853828996211287900e8bbffe86a9bf1`.
Changing its extension to `.py` does not change its binary module format. If
`GIACTXT` is absent and the original `.8mp2` import fails, stop and record
the exact error; the read-only check has not yet run.

The exact [manifest](../../deliver/FLOWALIGN/manifest.json) pins the Python
and image hashes. This is a prerequisite measurement, not an instruction to
launch the full image. Even `NATIVE 40` does not establish safe long-running
execution, handle lifetime, or a 1:1 port.

## Build and emulator validation

From the repository root, with the existing FLOWXFER kit and toolchain:

```powershell
python demo/flowce/build_xip_alignment_probe.py
python demo/flowce/validate_xip_alignment_probe.py
```

The builder verifies the original carrier and image SHA-256 hashes before
generating the checker. The validator provisions the supplied OS bundle,
transfers the module and Python program through guest USB, and replays three
cases. The reviewed screens show
[`NATIVE 40`](evidence/flowevo-xip-alignment-aligned.png) for the original
module, [`NATIVE 1`](evidence/flowevo-xip-alignment-missing.png) without it,
and [`NATIVE 41`](evidence/flowevo-xip-alignment-shifted.png) after deliberately
shifting the image one byte. All three reported zero guest resets. The
[validation record](../../deliver/FLOWALIGN/validate.json) contains Archive
offsets, image hashes, and screenshot hashes. The physical alignment result
remains pending until the owner runs the steps above.
