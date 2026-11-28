---
title: 431,044-byte OS memory calculator test
sidebar_position: 41
---

# 431,044-byte OS memory calculator test

The emulator FlowEVO image with a 200 KB Giac heap requested **431,044 bytes**
of OS-owned RAM and completed the `factor(X^99−1)` stress case. This bounded
SmartPad callback asks the calculator OS for that exact size, checks the first,
middle, and last word, restores them, releases the allocation, and returns to
usual SmartPad. It does **not** transfer or execute the 2 MB FlowEVO image.

The [ready kit](../../deliver/OSARENA431/manifest.json) targets OS
**7.1.0.4421**. On 2026-11-27, the owner reported the four expected results
in order: **`NATIVE 42`**, usual SmartPad, **`NATIVE 91`**, usual SmartPad. The
earlier [330,980-byte probe](hardware-owned-arena-331k-probe.md) passed on
hardware. Both are screen and interaction reports, not on-device memory
traces. The kit manifest's `physical_hardware_tested: false` field reflects
its build-time status before the owner ran it.

## Calculator steps

1. Confirm SmartPad opens its usual screen. Remove the previous `EV2DATA`,
   `EV2CODE`, and `EV2LOAD` files in TI Connect Evo.
2. Send `deliver/OSARENA431/EV2DATA.8mp2` and `EV2CODE.8mp2` as modules,
   and `EV2LOAD.py` as a Python program.
3. Run **EV2LOAD**. Expected: **`NATIVE 42`**. Quit Python.
4. Open SmartPad. Expected: its usual screen. Quit SmartPad normally.
5. Run **EV2LOAD** again. Expected: **`NATIVE 91`**. Confirm SmartPad still
   opens its usual screen.

If any result differs, record the exact screen. If the calculator remains
responsive, run step 5 to restore the SmartPad callback before replacing the
files. A pass covers one short allocation and release; it does not prove
long-running Giac behavior or the full image's Archive transfer.

## Build and emulator validation

From the repository root:

```powershell
python demo/flowce/build_phase2.py `
  --output .build/flowce/owned-arena-431k-kit `
  --sample-source demo/flowce/phase2_owned_arena_431k.cc `
  --owned-arena-probe
python demo/flowce/validate_owned_arena_callback.py `
  --sample-source demo/flowce/phase2_owned_arena_431k.cc `
  --build-output .build/flowce/owned-arena-431k-kit
```

The [emulator result](../../demo/flowce/evidence/flowevo-owned-arena-431k.json)
records guest USB delivery, firmware allocation and release traces, marker
91, a cleared category 0 slot, restored SmartPad, and zero guest resets.
The [manifest](../../deliver/OSARENA431/manifest.json) records SHA-256 hashes
and byte offsets **0, 215,520, and 431,040** for the checked words.
