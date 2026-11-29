---
title: Hardware callback allocation lifetime probe
sidebar_position: 28
---

# Hardware callback allocation lifetime probe

The full FlowEVO [callback fiber trial](owned-callback-fiber-trial.md) depends
on an OS-owned RAM allocation surviving after one SmartPad callback returns,
then being available to a later callback. This small probe checks exactly
that lifetime on the owner's calculator running OS **7.1.0.4421**. It does
not transfer or run the 2 MB FlowEVO image.

## Calculator procedure

The ready files and their hashes are in
[`deliver/CALLIFE`](../../deliver/CALLIFE/manifest.json).

1. Confirm SmartPad opens its usual screen. While it is usual, remove any
   previous `EV2DATA`, `EV2CODE`, and `EV2LOAD` files. Leave `GIACTXT`
   alone.
2. With WebTILP, transfer `EV2DATA.8mp2` and `EV2CODE.8mp2` as Python
   modules, then `EV2LOAD.py` as a Python program.
3. Run `EV2LOAD`. Expect **`NATIVE 42`**. Quit Python.
4. Open SmartPad. Expect its usual screen. Leave with **Y= / Quit**.
5. Run `EV2LOAD` again. Expect **`NATIVE 95`**. Reopen SmartPad and expect
   its usual screen.

Report the two numbers and both SmartPad results. Stop if a number differs,
SmartPad is custom, the unit freezes, or RAM clears. Leave the installed
files in place if the hook's state is uncertain.

The second loader now returns `NATIVE 95` **only if** the native callback
recorded success after checking the saved handle, data base, marker, and OS
descriptor in a later callback and releasing the allocation. Earlier
versions of this kit returned `NATIVE 95` on cleanup regardless of the
callback's result; use the three files in `deliver/CALLIFE` together.

## Build and emulator evidence

```powershell
python demo/flowce/build_phase2.py --output deliver/CALLIFE `
  --sample-source demo/flowce/phase2_callback_lifetime.cc `
  --callback-lifetime-probe
python demo/flowce/validate_callback_allocation_lifetime.py
```

The updated emulator validator sent the native modules and Python loader
through guest USB. It stopped at the first callback's return with category
0 descriptor `0x200f21e8` still live, then observed a later callback verify
and release the block. The first marker, return, and release occurred at
guest cycles 1,581,270,690; 1,581,270,704; and 1,581,385,427. The
second Python run displayed [NATIVE 95](evidence/callback-lifetime-hardware-kit-cleanup.png),
usual SmartPad reopened, and the guest reported zero resets. These are
emulator observations.

**Physical result (owner report, 2026-11-28):** The owner reported `42 and
then 95` after receiving this three-file kit and procedure. `NATIVE 95` is
conditional on the native second callback verifying the saved handle, data
base, marker, and descriptor and releasing the allocation. The owner did not
separately report the two SmartPad screens or supply a memory trace, so those
visual steps are not recorded as observed hardware results. The report
supports this exact 32 KiB two-callback lifetime path on the owner's OS
7.1.0.4421 calculator, subject to the delivered files matching the kit.

This physical `NATIVE 95` covers one 32 KiB allocation across two
callbacks. It does not establish a fixed base for the full roughly 430 KiB
FlowEVO allocation under memory pressure, safe use of the experimental
metadata words, successful first-key execution of the full image, or
persistence of the launcher across a loading-screen boot.

A [431,576-byte size-matched follow-up](hardware-callback-lifetime-431576-probe.md)
has since passed the same two-callback path in the emulator. Its calculator
result is still open.
