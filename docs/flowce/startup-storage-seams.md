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
These services remain placeholders. The ARM `double` substitute for CE
`real_t` has not been compared across all matrix values. `read_file()`,
`write_file()`, and `file_exists()` now have an optional **RAM-only diagnostic**
implementation for `session.xw` and `FocusUI`, described in the
[session record](session-ram-diagnostic.md). Other filenames and variable
types still have no implementation.

The image uses address-fixed Archive code plus trial RAM whose ownership by
the OS is unproven. The session buffer is erased during Quit restoration and
does not survive a fresh guest boot. A [native OS Archive service
diagnostic](archive-writer-diagnostic.md) now retains one fixed list across a
fresh emulator boot, but a bounded session file lifecycle, hardware memory
grant, and the remaining compatibility services are prerequisites for a full
port.
