---
title: Current 431,576-byte memory probe
sidebar_position: 63
---

# Current 431,576-byte memory probe

The corrected-key FlowEVO image with a 200 KB Newlib heap requests
**431,576 bytes** from the Evo OS. The earlier
[431,044-byte bounded probe](hardware-owned-arena-431k-probe.md) passed on
Conner's OS 7.1.0.4421 calculator, but it does not measure this exact
current request. This new bounded SmartPad callback asks for 431,576 bytes,
checks the first, middle, and final words at offsets 0, 215,788, and
431,572, restores their original contents, releases the handle, and returns
to usual SmartPad. It does not transfer or execute the 2 MB FlowEVO image.

The [kit](../../deliver/OSARENA431576/manifest.json) contains two small
modules and `EV2LOAD.py`. Its compiled Thumb image loads the literal
`0x000695d8` (431,576) as the firmware allocation argument. The
[emulator replay](../../demo/flowce/evidence/flowevo-owned-arena-431576.json)
sent the kit through guest USB, traced the firmware allocation and release,
observed the success marker 91, restored the original SmartPad callback,
and recorded zero guest resets. **This kit has not run on physical hardware.**

## Optional calculator check when available

1. Confirm SmartPad opens its usual screen. Remove only old `EV2DATA`,
   `EV2CODE`, and `EV2LOAD` test files if they are still installed.
2. Send `deliver/OSARENA431576/EV2DATA.8mp2` and `EV2CODE.8mp2` as modules,
   and `EV2LOAD.py` as a Python program.
3. Run **EV2LOAD**. Expected emulator result: **`NATIVE 42`**. Quit Python.
4. Open SmartPad. Expected emulator result: its usual screen. Quit normally.
5. Run **EV2LOAD** again. Expected emulator result: **`NATIVE 91`**. Check
   SmartPad again; it should show its usual screen.

Stop and report the exact screen if a result differs. If the calculator
remains responsive, the second EV2LOAD run restores the original SmartPad
callback before changing files. A pass would cover only one short
allocation and release of the current size. It would not resolve the
full-image first-key RAM clear or long-running memory safety.

## Build and emulator validation

From the repository root:

```powershell
python demo/flowce/build_phase2.py `
  --output .build/flowce/owned-arena-431576-kit `
  --sample-source demo/flowce/phase2_owned_arena_431576.cc `
  --owned-arena-probe
python demo/flowce/validate_owned_arena_callback.py `
  --sample-source demo/flowce/phase2_owned_arena_431576.cc `
  --build-output .build/flowce/owned-arena-431576-kit
```

The [manifest](../../deliver/OSARENA431576/manifest.json) records each
transfer file's SHA-256 and the exact request/word offsets. The source
and emulator validator are the same short callback path used for the
physically passed 431,044-byte variant, with only the request size changed.
