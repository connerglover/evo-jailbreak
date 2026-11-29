---
title: Size-matched callback lifetime probe
sidebar_position: 29
---

# Size-matched callback lifetime probe

The [32 KB callback lifetime probe](hardware-callback-lifetime-probe.md)
returned `NATIVE 42` and then conditional `NATIVE 95` on the owner's OS
7.1.0.4421 calculator. This follow-up uses the same small native callback
program and loader, but asks the firmware for **431,576 bytes**. That is the
OS request measured for the corrected-key 200 KB FlowEVO heap image in the
[memory pressure investigation](xip-memory-pressure-trial.md). The probe
does not transfer or execute the 2 MB FlowEVO image.

The four ready files and SHA-256 hashes are in
[`deliver/CALLIFE431`](../../deliver/CALLIFE431/manifest.json). The loader's
second `NATIVE 95` is conditional on native code checking the saved handle,
data address, marker, and OS descriptor in a later callback, then releasing
the allocation. Any other number is a failure or an unconfirmed path.

## Emulator result

The [guest USB replay](../../demo/flowce/evidence/flowevo-callback-lifetime-431576.json)
installed both modules and the Python loader, entered SmartPad twice, and
observed the 431,576-byte category 0 allocation still live when the first
callback returned. The second callback checked and released it. The OS
descriptor became zero, usual SmartPad reopened, and every stage reported
zero resets. The original 32 KB replay also passed after the builder change;
its native code SHA-256 stayed
`51427c352357f7143d37471c126141f2eec2fe9248d07613ae7d6284bfab8544`.

Build and validate from the repository root:

```powershell
python demo/flowce/validate_callback_allocation_lifetime.py `
  --allocation-bytes 431576 --output deliver/CALLIFE431
python demo/flowce/validate_callback_allocation_lifetime.py
```

The validator builds the kit, sends it through guest USB, checks both
callbacks and SmartPad restoration, and writes a disposable run under
`.build/flowce`. To build the kit without replaying the emulator:

```powershell
python demo/flowce/build_phase2.py --output deliver/CALLIFE431 `
  --sample-source demo/flowce/phase2_callback_lifetime.cc `
  --callback-lifetime-probe --callback-lifetime-bytes 431576
```

## Optional calculator procedure for later

This probe has **not** run on physical hardware. When a calculator check is
convenient, begin with usual SmartPad and the OS 7.1.0.4421 unit. Use all
three files from `deliver/CALLIFE431` together; they differ from the prior
`CALLIFE` kit.

1. While SmartPad is usual, remove the previous `EV2DATA`, `EV2CODE`, and
   `EV2LOAD` from the calculator. Leave `GIACTXT` alone.
2. Transfer `EV2DATA.8mp2` and `EV2CODE.8mp2` as Python modules with
   WebTILP. Transfer `EV2LOAD.py` as a Python program.
3. Run `EV2LOAD`. Record its exact `NATIVE` number. The expected install
   number is `NATIVE 42`.
4. If it showed `NATIVE 42`, quit Python, open SmartPad, record whether its
   usual screen appears, and leave it with Y= / Quit.
5. Run `EV2LOAD` again. Record its exact number; `NATIVE 95` means the
   second callback's checks and release passed. Reopen SmartPad and record
   whether its usual screen appears.

Stop at any unexpected number, screen, freeze, or reset. A result other than
`42 → 95` must not be described as a passed lifetime check.

Even a physical `42 → 95` would establish only one size-matched allocation
across two short callbacks. It would not prove stable pointers during Giac
work, first-key execution of the full image, persistence after a loading
screen boot, or safe behavior under memory pressure.
