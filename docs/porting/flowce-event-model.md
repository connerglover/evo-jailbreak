---
title: Bridging FlowEVO's blocking keys
sidebar_position: 5
---

# Bridging FlowEVO's blocking keys

Standard FlowCE calls `Console_GetLine()` inside `main1()` and waits for keys
through CE services. The Evo SmartPad hook instead receives an event, returns
to the OS, and receives the next event in a later callback. A direct call to
upstream `main1()` would block the OS event path at the first key wait.

## Emulator proof

```powershell
python demo/flowce/link_phase3.py --compile-all
python demo/flowce/probe_phase3_guest.py --fiber --flowce-answer
```

The test starts a blocking loop on a separate ARM stack, suspends it at an
empty key wait, and resumes it when a later SmartPad callback receives a key.
An assembly context switch saves and restores `r4`–`r11`, `sp`, and the return
PC according to the ARM calling convention. The separate stack starts at
trial address `0x20160000`; the callback stack starts at `0x2017fff0`.
The test uses four calculator keys (`1`, `add`, `1`, `Enter`) across callbacks.
The recorded guest run linked a **1,259,548-byte** image at `0x00ecc7b0`,
counted **five yields and four resumes**, traced the ARM fiber entry and all
four pinned FlowCE answer stages, kept a C++ frame intact across the resumes,
displayed `2` from native Giac, and restored
SmartPad after leaving. Evidence is in ignored
`.build/flowce/giac-guest-akvo_ybc/` and its `summary.json`.

The newer [shared fiber service](../flowce/main-fiber.md) moves the yield and
resume state out of the demo UI. Its guest probe uses FlowCE's `GetKey()`
adapter, tests body return, and restores SmartPad. A later
[diagnostic `main1()` run](../flowce/main-startup-diagnostic.md) reached the
upstream console with that fiber, but an OS resource reload overwrote the
SmartPad hook after its first key. A separate
[direct-keypad experiment](../flowce/main-direct-diagnostic.md) kept
`main1()` inside the callback and completed three calculations in the emulator.
Neither path has a hardware-safe lifecycle or full editor parity.

The later [owned callback image](../flowce/owned-callback-fiber-trial.md)
replays a much wider key, CAS, graph, File, and Quit set. When porting UI
branches, validate their guest control flow as well as their rendered
screens. The [probability Tests-card replay](../flowce/callback-probability-trial.md#tests-card-reset-and-repair)
found a pinned source call that passed a null pointer to a drawing function
which dereferenced five labels. The Evo build overlay substitutes the
already prepared non-null probability tabs. The original source remains
pinned; the failing guest trace and repaired replay are retained.

## Requirements before using the real lifecycle

1. Extend the assembly context switch only after testing deeper C++ call
   stacks, stack alignment, cancellation, and any floating-point state used
   by the final compiler target. The current toolchain uses a no-FPU ABI.
2. Map the complete Evo event set to FlowCE's CE key codes, including 2nd,
   alpha, held keys, ON cancellation, idle wake, and quit. The probe only
   handles digits, `+`, and `Enter`.
3. Establish OS-owned memory for the stack, indexed framebuffer, Giac heap,
   and initialized data. The addresses above are emulator trial locations.
4. Port the CE startup and services used by `main1()`: `k_csdk.c`, `main.cc`,
   `file.cc`, palette/status, variable storage, and session save/restore.
   The [storage boundary](../flowce/phase-4-storage-audit.md) explains why
   archive retention is not an app save API.
5. Test repeated resume, nested calls, cancellation during CAS work, cold
   boot, and cleanup in the emulator, then validate the resulting loader on
   physical hardware. The fiber image must not be transferred to hardware.
