---
title: Phase 2 loader evidence
sidebar_position: 5
---

# FlowCE Phase 2: application loader and ARM runtime

**Status (2026-11-26):** The first archive-backed ARM image passed the
emulator validator, and the owner [reported `02 pass` on hardware](hardware-results-2026-11-26.md).
The owner also [reported the deliberately invalid-image test passing](hardware-results-2026-11-26.md).
Phase 2 is still in progress. The [image guide](../building/archive-image.md)
describes its format and build.

This slice adds a versioned header, checksums, guest-side flash discovery,
initialized and zeroed data, one relocation, one C++ static constructor, a
small allocator, a dedicated callback stack, guarded install/removal, and a
corrupt-package rejection path. The sample uses real Thumb instructions
executed by the guest from archived flash. No on-device C++ compiler or
MicroPython translation layer is involved.

## Repeated emulator result

`python demo/flowce/validate_phase2.py` built and sent `EV2DATA.8mp2`,
`EV2CODE.8mp2`, and `EV2LOAD.py` through guest USB into a freshly provisioned
OS 7.1.0.4421 emulator. The loader scanned guest flash and chose the unique
aligned code copy at **`0x00fffcb0`**. The Python shell displayed
[`NATIVE 42`](evidence/phase2-install.png), then the SmartPad callback's
guest trace included:

```text
N 00fffcb4: ldr.w sp, [pc, #16]
N 00fffcb8: bl 0xfffd08
N 00fffcf8: movs r2, #42
N 00fffcc6: bx r12
```

Guest memory checks found initialized value **7**, zeroed value **0**,
constructed value **12**, the RAM-to-code function pointer matching the
actual archive address, allocator usage **4 bytes**, and result marker **42**.
The second launcher run displayed [`NATIVE 95`](evidence/phase2-cleanup.png),
restored the firmware SmartPad slot `0x00674390`, and cleared the candidate
arena. A second fresh guest with a deliberately altered code digest displayed
[`NATIVE 0`](evidence/phase2-rejected.png); its slot remained `0x00674390`
and the arena was untouched.

The sample's Thumb `.text` is 204 bytes (SHA-256
`6a96eb096f162fab0544d01939f629eae605eb3fb266b9cea6f8a14c97a6f62e`).
The transmitted code and data modules have SHA-256 hashes
`41f39a19082284094b7a4e0b7f049dba2afcdf8c7affaae1eb65af34d4fca0f0`
and `cef30b3d7827da1763e80ba64a5c6211619993e46633037481236fb8bf35b1a2`.
The full local guest reports, screenshots, and state files are under
`.build/flowce/phase2-7_5p3lgz`; rerunning the validator creates a new folder.

The following remain for Phase 2 completion:

1. A general image format with multiple code/data sections and assets rather
   than the prototype's one of each.
2. A stable app-owned RAM reservation, bounded heap and stack policy, and
   rollback across all entry/exit failures. The current 4 KiB arena is only a
   guarded candidate.
3. A native service ABI for display, events, time, files, allocation,
   cancellation, and launcher return. The sample currently demonstrates
   allocation and SmartPad event forwarding only.
4. More than one real application image, update behavior, and broader
   hardware recovery and power-cycle tests.

The firmware bundle confirms OS 7.1.0.4421 launcher and SmartPad records.
The emulator shows mapped-flash instruction fetch and callback dispatch.
The owner's pass supports the physical installer/SmartPad route for this
small image, but it does not include a hardware instruction trace, flash
placement dump, cache test, or long-off result. The guest scanner removes
the earlier host-computed flash address from the installed launcher, but
its scan range and candidate RAM addresses still need physical confirmation.
