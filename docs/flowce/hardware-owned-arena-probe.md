---
title: SmartPad OS memory hardware probe
sidebar_position: 28
---

# SmartPad OS memory hardware probe

This small native callback checks whether the TI-84 Evo OS 7.1.0.4421
allocator supplies a 32 KiB category 0 block **after Python exits and
SmartPad opens**. It writes and reads one word in that block, restores the
word, releases the block, and checks that the allocator slot clears. It
installs through the same Phase 2 guest-facing Python and Archive path used
in the earlier hardware test. It does not run the large FlowEVO image or
prove an allocation will remain stable through a full session.

Running this allocator call *inside Python* returned no block in the
emulator because Python already occupied category 0. That one-shot variant
was discarded. The packaged callback runs after leaving Python and was
validated through guest delivery in the emulator.

## Calculator test

Use only on the calculator showing **OS 7.1.0.4421** in About. The ready
files are in [`deliver/OSARENA`](../../deliver/OSARENA/manifest.json).

1. Confirm SmartPad opens its **usual** screen. After the owner's long
   loading-screen boot, the old hijack was gone. If a custom screen appears,
   remove it using its own installer before this test.
2. In TI Connect Evo, remove any old `EV2DATA`, `EV2CODE`, and `EV2LOAD`
   files while SmartPad is usual. Send the new `EV2DATA.8mp2` and
   `EV2CODE.8mp2` as modules, then `EV2LOAD.py` as a Python program.
3. Run **EV2LOAD** in Python. Expected: **`NATIVE 42`**. Quit Python.
4. Open **SmartPad**. It should show its usual screen. Leave with
   **Y= / Quit**.
5. Run **EV2LOAD** again. Expected: **`NATIVE 91`**. This is the probe's
   success result and restores the original SmartPad callback. Open
   SmartPad once more to confirm its usual screen.

Please report the two `NATIVE` numbers and whether SmartPad opened and
closed normally. If any number differs, or the calculator freezes or
restarts, stop the test and report the exact screen; leave the files in
place until the hook state is understood. Do not replace Archive modules
while a hook may still use them.

The `NATIVE 91` result means the callback ran its own allocation, one-word
read/write, release, and descriptor checks. It does **not** attest to
memory movement under pressure, cold-boot behavior, larger allocations,
or a safe full FlowEVO memory layout.

**Physical result (owner report, 2026-11-27):** The owner observed
`NATIVE 42`, the usual SmartPad screen, `NATIVE 91`, and the usual SmartPad
screen again. That matches the complete calculator checklist. It is a
screen-level hardware result, not an independent instruction trace or RAM
dump. The probe's checked return path supports 32 KiB category 0 allocation
and release in this lifecycle on the owner's OS 7.1.0.4421 device. It does
not establish the block's address, movement under pressure, availability
during a large Giac session, or full FlowEVO memory ownership.

## Build and emulator validation

From the repository root with the pinned firmware bundle, Arm GNU
Toolchain, Python, and sibling emulator checkout:

```powershell
python demo/flowce/build_phase2.py `
  --output .build/flowce/owned-arena-kit `
  --sample-source demo/flowce/phase2_owned_arena.cc `
  --owned-arena-probe
python demo/flowce/validate_owned_arena_callback.py
```

The [emulator report](../../demo/flowce/evidence/flowevo-owned-arena-callback.json)
records traced entry into firmware allocation wrapper `0x00451020` and
release routine `0x0044ec6c`, marker 91, cleared category 0 slot, original
SmartPad restoration, and zero guest resets. The cleanup screenshot showed
`NATIVE 91`; the callback screenshot showed usual SmartPad. The
[`manifest.json`](../../deliver/OSARENA/manifest.json) has hashes of the
three transferable files.

![Emulator Python output after the allocator probe and cleanup](evidence/owned-arena-cleanup.png)

![Emulator SmartPad screen during the allocator probe](evidence/owned-arena-smartpad.png)
