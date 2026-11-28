---
title: 330,980-byte OS memory calculator test
sidebar_position: 40
---

# 330,980-byte OS memory calculator test

The preceding FlowEVO named-file and script image requested **330,980 bytes**
from the OS allocator. This bounded SmartPad callback requests that same
amount, writes and checks the first, middle, and last word, restores those
words, releases the OS allocation, and returns to usual SmartPad. It does
not install the 2 MB FlowEVO image or run Giac on hardware.

The [ready kit](../../deliver/OSARENA331/manifest.json) contains three files
with SHA-256 hashes. It targets **OS 7.1.0.4421** only. This is a separate
test from the earlier [330,888-byte probe](hardware-owned-arena-330k-probe.md)
that the owner reported passing.

## Calculator steps

1. Confirm SmartPad opens its usual screen. Remove the previous `EV2DATA`,
   `EV2CODE`, and `EV2LOAD` files in TI Connect Evo.
2. Send `deliver/OSARENA331/EV2DATA.8mp2` and `EV2CODE.8mp2` as modules,
   and `EV2LOAD.py` as a Python program.
3. Run **EV2LOAD**. Expected: **`NATIVE 42`**. Quit Python.
4. Open SmartPad. Expected: its usual screen. Quit SmartPad normally.
5. Run **EV2LOAD** again. Expected: **`NATIVE 91`**. Confirm SmartPad
   still opens its usual screen.

Report the two numbers and both SmartPad results. If a screen differs, stop
and report exactly what appears before replacing these files. If the
calculator is responsive, still run step 5 because it restores the callback.
This test does not establish full-image viability even if all four results
match.

## Build and emulator check

From the repository root with the pinned OS bundle, Arm GNU Toolchain,
Python, and sibling emulator checkout:

```powershell
python demo/flowce/build_phase2.py `
  --output .build/flowce/owned-arena-331k-kit `
  --sample-source demo/flowce/phase2_owned_arena_331k.cc `
  --owned-arena-probe
python demo/flowce/validate_owned_arena_callback.py `
  --sample-source demo/flowce/phase2_owned_arena_331k.cc `
  --build-output .build/flowce/owned-arena-331k-kit
```

The [emulator result](../../demo/flowce/evidence/flowevo-owned-arena-331k.json)
records guest USB delivery, allocation and release firmware traces, marker
91, a cleared category 0 slot, restored SmartPad, and zero guest resets.
The [manifest](../../deliver/OSARENA331/manifest.json) records checked word
offsets **0, 165,488, and 330,976**. On **2026-11-27**, the calculator owner
reported the four expected physical results in order: **`NATIVE 42`**, usual
SmartPad, **`NATIVE 91`**, usual SmartPad. This is a screen and interaction
report from OS **7.1.0.4421**, not an on-device memory trace. The callback's
checked words and allocation size are established by the package source and
emulator trace; the owner did not inspect those words directly on hardware.
The manifest was generated before this owner report, so its
`physical_hardware_tested: false` field records the build-time status.

The later modifier- and angle-enabled diagnostic image requests **331,012 bytes**.
This probe does not test that larger request.

This physical pass establishes only this short callback's behavior at the
exact allocation size. It does not prove the full image's 2 MB Archive
transfer, long Giac session, XIP relocation, script USB carrier, theme or
session persistence, or OS handle behavior under sustained memory pressure.
