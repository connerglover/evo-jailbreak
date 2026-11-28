---
title: 96,624-byte OS memory calculator test
sidebar_position: 31
---

# 96,624-byte OS memory calculator test

This small SmartPad callback requests **96,624 bytes** from the OS category
0 allocator, the exact mutable-image size used by the
[PIC owned-data emulator trial](pic-owned-data-trial.md). It checks the first,
middle, and last word, restores them, releases the block, and restores the
original SmartPad callback. It does **not** install the large FlowEVO image.

The [ready kit](../../deliver/OSARENA96/manifest.json) contains three files
for TI Connect Evo and their SHA-256 hashes. Use it only on a calculator
showing OS **7.1.0.4421** in About.

## Calculator steps

1. Confirm SmartPad opens its usual screen. The earlier 32 KiB test should
   already have restored it.
2. In TI Connect Evo, remove the old `EV2DATA`, `EV2CODE`, and `EV2LOAD`
   files. Send `deliver/OSARENA96/EV2DATA.8mp2` and `EV2CODE.8mp2` as
   modules, then `EV2LOAD.py` as a Python program.
3. Run **EV2LOAD**. Expected: **`NATIVE 42`**. Quit Python.
4. Open SmartPad. Expected: its usual screen. Quit SmartPad normally.
5. Run **EV2LOAD** again. Expected: **`NATIVE 91`**. Open SmartPad once more
   and confirm its usual screen.

Report the two numbers and both SmartPad results. If they differ, stop and
report the exact screen before replacing these files. The second run is the
cleanup step even when the allocation check fails.

`NATIVE 91` would support that this one 96,624-byte request, edge-word test,
and release succeeded after Python exited on that calculator. It would not
prove the block stays put during a long Giac session, survives pressure or
sleep, or makes the other FlowEVO memory regions safe.

## Build and emulator validation

From the repository root with the pinned bundle, Arm GNU Toolchain, Python,
and sibling emulator checkout:

```powershell
python demo/flowce/build_phase2.py `
  --output .build/flowce/owned-arena-96k-kit `
  --sample-source demo/flowce/phase2_owned_arena_96k.cc `
  --owned-arena-probe
python demo/flowce/validate_owned_arena_callback.py `
  --sample-source demo/flowce/phase2_owned_arena_96k.cc `
  --build-output .build/flowce/owned-arena-96k-kit
```

The [emulator record](../../demo/flowce/evidence/flowevo-owned-arena-96k.json)
reports the firmware allocator and release instruction traces, marker 91,
cleared descriptor slot, restored SmartPad, and zero resets. The
[`manifest.json`](../../deliver/OSARENA96/manifest.json) identifies the
transferred files and checked word offsets. On the owner's calculator running
OS 7.1.0.4421, the reported physical sequence was **`NATIVE 42`, usual
SmartPad, `NATIVE 91`, usual SmartPad**. This confirms the bounded request,
edge-word check, release, and callback cleanup for that run. It does not
establish long-session stability or the larger memory requirement.
