---
title: 330,888-byte OS memory calculator test
sidebar_position: 37
---

# 330,888-byte OS memory calculator test

This bounded SmartPad callback requests **330,888 bytes**, matching the
combined [FlowEVO Archive session image](xip-archive-session-trial.md). It
checks the first, middle, and last word, restores their previous contents,
releases the OS category 0 allocation, and returns to usual SmartPad. It
does **not** install the 2 MB FlowEVO image or use the Archive session
adapter on hardware.

The [ready kit](../../deliver/OSARENA330/manifest.json) contains three TI
Connect Evo files and their SHA-256 hashes. Use only on OS **7.1.0.4421**.

## Calculator steps

1. Confirm SmartPad opens its usual screen. Remove the old `EV2DATA`,
   `EV2CODE`, and `EV2LOAD` files in TI Connect Evo.
2. Send `deliver/OSARENA330/EV2DATA.8mp2` and `EV2CODE.8mp2` as modules,
   and `EV2LOAD.py` as a Python program.
3. Run **EV2LOAD**. Expected: **`NATIVE 42`**. Quit Python.
4. Open SmartPad. Expected: its usual screen. Quit SmartPad normally.
5. Run **EV2LOAD** again to restore the original callback. Expected on a
   successful allocation: **`NATIVE 91`**. Confirm SmartPad still opens its
   usual screen.

Report both outputs and both SmartPad results. If anything differs, stop
and report the exact screen before replacing these files. If the calculator
remains responsive, still run step 5 because that performs cleanup. Do not
reinstall after a reset or unexpected screen until the result is reviewed.

`NATIVE 91` would support one short allocation, three word checks, release,
and callback cleanup at the combined image's exact request size. It would
not prove a long Giac session, stable OS handles under memory pressure,
physical 2 MB Archive transfer, or persistent session writes.

## Build and emulator validation

From the repository root with the pinned bundle, Arm GNU Toolchain, Python,
and sibling emulator checkout:

```powershell
python demo/flowce/build_phase2.py `
  --output .build/flowce/owned-arena-330k-kit `
  --sample-source demo/flowce/phase2_owned_arena_330k.cc `
  --owned-arena-probe
python demo/flowce/validate_owned_arena_callback.py `
  --sample-source demo/flowce/phase2_owned_arena_330k.cc `
  --build-output .build/flowce/owned-arena-330k-kit
```

The [emulator record](../../demo/flowce/evidence/flowevo-owned-arena-330k.json)
records the firmware allocation and release traces, marker 91, cleared
category 0 slot, restored SmartPad, and zero resets. The manifest names the
checked word offsets: 0, 165,444, and 330,884 bytes. On 2026-11-27, the
owner reported **`NATIVE 42`, usual SmartPad, `NATIVE 91`, usual SmartPad**
for this exact kit. That is a physical screen observation for the bounded
callback, not an on-device trace of the allocator or the full FlowEVO image.
