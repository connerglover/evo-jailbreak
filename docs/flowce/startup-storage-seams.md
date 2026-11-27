---
title: FlowCE startup and storage seams
sidebar_position: 18
---

# FlowCE startup and storage seams

The pinned standard FlowCE source now cross-compiles all **22 of 22**
top-level C++ units for Evo ARM. This is an object compile audit, not an
application link or an emulator run of `main1()`. The verified runtime still
uses the smaller Evo input loop described in the [math renderer](math-renderer.md).

## Reproduce the audit

```powershell
python demo/flowce/probe_upstream_ui.py --all
arm-none-eabi-nm -u .build/flowce/upstream-ui/main.o
arm-none-eabi-nm -u .build/flowce/upstream-ui/file.o
```

The command exits zero and writes per-unit logs plus
`.build/flowce/upstream-ui/report.json`. It checks the Phase 0 FlowCE and
Giac revisions before building a disposable source overlay at
`.build/flowce/phase3/src`. The pinned checkout is left unchanged.
`main.o` contains the `main1()` and `evo_flowce_stack_bounds()` symbols, and
the symbol listings show the service calls that still need implementations.
The [main-loop link audit](main-link-audit.md) now collects the 201-object
link attempt and its exact missing service list.

## What the overlay changes

`main.cc` no longer compiles its CE app entry or eZ80 stack-switch assembly
for `EVO_ARM`; its actual `main1()` remains compiled. A guest launcher must
provide the owned stack and call `evo_flowce_stack_bounds(bottom, top)` before
running it. The CE installer AppVar deletion is excluded. Its quit path
requires `evo_flowce_stop()`, and equation writes call
`evo_equation_write(name, token_bytes, length)`.

`file.cc` calls `evo_equation_read(name, &bytes, &length)` and abstract
`evo_matrix_dims()` / `evo_matrix_element()` services. Matrix names A through
J are mapped as names for the future adapter. Its local CE `real_t`
arithmetic is expressed with ARM `double`; exact compatibility of matrix
number conversion is not established. The read adapter must keep returned
bytes valid while `get_tivar()` detokenizes them.

These are **declarations and compile seams**. There is no Evo-backed
equation or matrix store, no verified file lifecycle, and no guest `main1()`
execution. Other service calls in `main1()` still need the real keyboard,
console, focus, clock, power, cancellation, and persistence adapters. In
particular, neither the `main.cc` nor `file.cc` object is present in the
current large guest image. The next runtime gate is to link `main1()` and
its dependency set, supply owned memory and these services, then validate
startup, calculation, save, quit, and restore through SmartPad.

The compile result says nothing about physical hardware feasibility.
The large guest image still uses address-fixed Archive code and trial RAM.
