---
title: Allocation across SmartPad callbacks
sidebar_position: 24
---

# Allocation across SmartPad callbacks

FlowCE's main loop waits for a key. A SmartPad callback that remains active
through that wait has repeatedly cleared RAM after the first key on the
owner's calculator. A cooperative application fiber could return control to
the OS between keys, but its RAM must survive those separate callbacks.
This small emulator trial checks **that prerequisite** on Evo OS 7.1.0.4421.
It does not run the full FlowEVO image.

## Reproduce

From the repository root, with the ARM tools, MicroPython v5 compiler and
sibling emulator checkout used by the [Phase 2 loader](phase-2.md):

```powershell
python demo/flowce/validate_callback_allocation_lifetime.py
```

The validator builds the [native probe](../../demo/flowce/phase2_callback_lifetime.cc)
and Phase 2 loader, provisions a fresh guest, transfers both modules and
`EV2LOAD.py` through guest USB, and installs the SmartPad callback. The
callback requests 32 KiB from the firmware's category 0 allocator, writes a
marker inside that block, and returns. On the next OS callback, it checks
the same handle, data base, and marker, then releases the allocation. The
validator stops at the first callback's return instruction, so the ordering
is checked rather than inferred from later counters. It then checks normal
SmartPad, uninstalls the hook, returns Home, and reopens SmartPad. A fresh
`.build/flowce/callback-lifetime-*/` directory contains the flash, states,
screens and logs for each run.

## Observed emulator result

| Event | Guest cycle | Category 0 descriptor |
| --- | ---: | --- |
| First callback writes marker 92 | 1,581,270,507 | `0x200f21e8` |
| First callback reaches its return branch | 1,581,270,521 | `0x200f21e8` |
| Later callback checks the same allocation, releases it, writes marker 95 | 1,581,385,160 | `0` |

The later callback was delivered after the launch key was released. The
native probe compared the saved handle's data base and the value it had
written to the block before releasing it. The [usual SmartPad screen](evidence/flowevo-callback-allocation-smartpad.png)
appeared afterward; after the hook was removed, SmartPad reopened with the
same reviewed pixels. All guest stages reported zero AIRCR resets. The
[recorded result](../../demo/flowce/evidence/flowevo-callback-allocation-lifetime.json)
contains the source and code hashes, event cycles, and screen hash.

This establishes that **one OS-owned allocation can remain live across two
SmartPad callbacks in this emulator run**. The Phase 2 loader still uses a
small trial SRAM arena, and this test does not establish that a long-lived
431,576-byte allocation stays fixed or survives physical callbacks. A later
[hardware kit](hardware-callback-lifetime-probe.md) returned the conditional
`NATIVE 95` result for the small 32 KiB two-callback path. It
also does not solve the [older full-image callback resource reload](callback-resource-reload.md)
or the current calculator's first-key RAM reset. The
[owned callback fiber trial](owned-callback-fiber-trial.md) now reuses the full
image's allocation and relocated data across key callbacks, reserves owned
callback and fiber stacks, and releases the allocation after SmartPad Quit
in the emulator. Its full-image physical lifecycle remains untested.
