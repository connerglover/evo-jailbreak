---
title: FlowEVO startup and storage seams
sidebar_position: 18
---

# FlowEVO startup and storage seams

FlowEVO is a TI-84 Evo port of Tommy Bell's FlowCE, written by Codex under
Conner Glover's supervision. The pinned standard FlowCE v2.4 source
cross-compiles all 22 top-level C++ units for ARM. Its original `main1()` now
links and runs from an archived image through the SmartPad tile in the
emulator. The [direct main-loop record](main-direct-diagnostic.md) covers
calculations, menus, graph, and keypad input. This is a diagnostic image,
not a complete or hardware-ready app.

## Reproduce the compile and link audits

```powershell
python demo/flowce/probe_upstream_ui.py --all
python demo/flowce/probe_main_link.py
arm-none-eabi-nm -u .build/flowce/upstream-ui/main.o
arm-none-eabi-nm -u .build/flowce/upstream-ui/file.o
```

The builds use a disposable source overlay at `.build/flowce/phase3/src`;
the pinned source checkout remains untouched. `main.cc` excludes the CE app
entry and eZ80 stack switch under `EVO_ARM`. The Evo launcher supplies a
trial stack and calls `evo_flowce_stack_bounds()`. The CE installer AppVar
deletion is excluded. The original Quit path calls `evo_flowce_stop()`.

`file.cc` routes equation and matrix access through `evo_equation_read()`,
`evo_equation_write()`, `evo_matrix_dims()`, and `evo_matrix_element()`.
The [equation Archive trial](xip-equation-archive-trial.md) implements
FlowCE-local Y0–Y9 export and import in the emulator. It does not expose OS
equation variables; matrix services remain placeholders. The ARM `double` substitute for CE
`real_t` has not been compared across all matrix values. The current emulator
diagnostic stores the upstream `session.xw`, `FocusUI` theme, named `.xw`
sessions, downloaded scripts, and FlowEVO-local equations in versioned
Archive modules. The [named-file trial](xip-archive-named-trial.md),
[script trial](xip-archive-script-trial.md), and
[equation trial](xip-equation-archive-trial.md) record guest UI and fresh boot
checks. Evo OS variables and matrix access remain open.

The current image executes from Archive through a guest-side relocation
scanner and requests its mutable RAM from the firmware allocator in the
emulator. Its session and theme adapters select the newest valid generation
and recover an older one after deliberate corruption. The physical
calculator has verified smaller allocator probes, but not this large image,
the storage adapter, or long-session memory pressure. Interrupted writes,
power loss during replacement, and storage pressure remain untested.
