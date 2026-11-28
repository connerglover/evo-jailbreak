---
title: 306,196-byte OS memory calculator test
sidebar_position: 33
---

# 306,196-byte OS memory calculator test

This small SmartPad callback requests **306,196 bytes** from the OS category
0 allocator. This matched the initial combined request in the
[FlowEVO work memory emulator trial](pic-owned-work-trial.md); its later
Quit-enabled build requests **306,204 bytes**, eight more. The probe writes and
restores the first, middle, and last word, releases the block, and restores
the original SmartPad callback. It does **not** install the large FlowEVO
image or run Giac on the calculator.

The [ready kit](../../deliver/OSARENA306/manifest.json) contains the three
TI Connect Evo files and their hashes. Use only on OS **7.1.0.4421**.

## Calculator steps

1. Confirm SmartPad opens its usual screen. Remove the previous `EV2DATA`,
   `EV2CODE`, and `EV2LOAD` files in TI Connect Evo.
2. Send `deliver/OSARENA306/EV2DATA.8mp2` and `EV2CODE.8mp2` as modules,
   and `EV2LOAD.py` as a Python program.
3. Run **EV2LOAD**. Expected: **`NATIVE 42`**. Quit Python.
4. Open SmartPad. Expected: its usual screen. Quit SmartPad normally.
5. Run **EV2LOAD** again to restore the original callback. Expected on a
   successful allocation: **`NATIVE 91`**. Confirm SmartPad still opens its
   usual screen.

Report both outputs and both SmartPad results. If an output differs, record
it exactly; still run step 5 if the calculator remains responsive, because
that step performs cleanup. Do not reinstall the probe after a reset or
unexpected screen until the result has been reviewed.

`NATIVE 91` after the second run would support a single short 306,196-byte
allocation, three edge-word checks, and release on that calculator. It would
not prove the extra eight bytes, stable memory during a long FlowEVO session,
sleep, or OS pressure.

## Build and emulator validation

From the repository root with the pinned bundle, Arm GNU Toolchain, Python,
and sibling emulator checkout:

```powershell
python demo/flowce/build_phase2.py `
  --output .build/flowce/owned-arena-306k-kit `
  --sample-source demo/flowce/phase2_owned_arena_306k.cc `
  --owned-arena-probe
python demo/flowce/validate_owned_arena_callback.py `
  --sample-source demo/flowce/phase2_owned_arena_306k.cc `
  --build-output .build/flowce/owned-arena-306k-kit
```

The [emulator result](../../demo/flowce/evidence/flowevo-owned-arena-306k.json)
recorded the firmware allocator and release traces, marker 91, empty
category 0 slot, restored SmartPad, and zero resets. The kit manifest names
the checked word offsets: 0, 153,096, and 306,192 bytes. On the owner's
calculator running OS 7.1.0.4421, the reported physical sequence was
**`NATIVE 42`, usual SmartPad, `NATIVE 91`, usual SmartPad**. This supports
the bounded allocation, edge-word check, release, and callback cleanup in
that run. It does not establish the extra eight bytes, long-session stability,
or the full FlowEVO image on hardware.
