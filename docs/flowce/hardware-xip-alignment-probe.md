---
title: Full-image Archive alignment check
sidebar_position: 48
---

# Full-image Archive alignment check

The owner reported that TI Connect Evo rejected the 2 MB `GIACTXT.8mp2`
module as invalid. WebTILP then transferred it without a warning. The current
guest-side launcher scanner only accepts a **4-byte-aligned** image address.
This read-only check determines whether the transferred image meets that
requirement before attempting to install a SmartPad hook.

The 180-byte native checker in
[`XIPALN.py`](../../deliver/FLOWALIGN/XIPALN.py) scans for the same
2,025,244-byte image as `XIPCHK`, checks its signature and FNV-1a hash,
rejects missing or duplicate matches, and returns the matched address
modulo 4. It does not execute the image or write the SmartPad callback.

## Calculator steps

1. If `GIACTXT` is already listed in Archive, leave it there. Otherwise send
   [`GIACTXT.8mp2`](../../deliver/FLOWXFER/GIACTXT.8mp2) as a module.
   The owner used WebTILP after TI Connect Evo rejected this 2 MB file.
   Do not send a second copy while one is already listed.
2. Send [`XIPALN.py`](../../deliver/FLOWALIGN/XIPALN.py) as a Python
   program, then run **XIPALN** in the Python app.
3. Record the exact `NATIVE` number. `NATIVE 40` means the image starts at
   address mod 4 = 0. `NATIVE 41`, `42`, or `43` means mod 4 = 1, 2, or 3.
   `NATIVE 1` means the image was not found; `NATIVE 2` means more than one
   matching image was found. If transfer or Python reports another error,
   record it and stop.
4. If the calculator is responsive, open SmartPad. It should show its usual
   screen. The checker does not install FlowEVO.

The repository's module is 2,025,399 bytes with SHA-256
`94ea72fd4a9827d0bd97354be5f697a7853828996211287900e8bbffe86a9bf1`.
Changing its extension to `.py` does not change its binary module format.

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
offsets, image hashes, and screenshot hashes.

On 2026-11-28, the owner reported **`NATIVE 40` from `XIPALN`**, usual
SmartPad afterward, and no WebTILP transfer warning. This is a screen report
from the physical OS 7.1.0.4421 calculator. Given the checker's 16-byte
signature, full-image FNV-1a scan, and duplicate rejection, it supports one
matching archived image at an address divisible by four. It is not an
on-device address dump or proof of full-image execution.
The owner also saw `GIACTXT MPY` in **Mem Management/Delete → Python
Programs**. The carrier intentionally contains an MPY wrapper; leave it
installed but do not import or run it as a Python program.
