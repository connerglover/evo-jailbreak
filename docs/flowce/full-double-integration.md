---
title: Full-double Giac and integral bring-up
sidebar_position: 28
---

# Full-double Giac and integral bring-up

FlowEVO is a port of Tommy Bell's standard FlowCE v2.4, written by Codex
under Conner Glover's supervision. This record covers two emulator defects
found while running the original integral and worked-steps paths through
SmartPad on OS 7.1.0.4421. The pinned upstream source is copied into
`.build/FlowCE/phase3/` before the Evo overlay is applied; upstream files
are not modified.

## Numeric representation

The earlier Arm build used Giac's compact `gen` layout. That layout stores a
type byte inside the eight bytes of a `double` on this 32-bit target. A GDB
inspection found that constructing `gen(0.37)` read back as
`0.35944091796875`; `gen(-0.61)` read back as `-0.59388671875`.
This was enough to make numerical checks reject a valid Power-rule step,
although a simple integral answer could still appear correct.

The build now defines `DOUBLEVAL`, which gives the value all eight bytes and
moves the type/subtype fields after it. The Evo source overlay also updates
static Giac alias layouts and the lexer entry layout to match the larger
`gen`. In particular, `ref_symbolic` needs padding before its symbolic
member and again before the `gen` leaf; the overlay checks both offsets at
compile time. Without that padding, the smaller nine-expression guest probe
reached `solve` with a callback address of `0x20` and reset. After the fix,
all nine expected guest results passed again. Four CE-disabled Giac
functions retained by this link are explicit traps, and the spreadsheet
pointer is null; calling a disabled function indicates an unfinished port
rather than a valid result.
All 170 Giac/uSTL/tommath source units compiled in this configuration.

The larger layout exposed a separate tagged-pointer bug. The parser
resolved `integrate` to a function value of `0x80ff6ced`: bit 31 and bit 0
are tags, while the aligned `__integrate` object is at `0x00ff6cec` in that
image. The prior Evo mask cleared only bit 31. In `add_autosimplify()`, the
resulting `0x00ff6ced` caused a string read from `0x0000ff6d`, which was
erased flash, before `_integrate()` ran. The overlay now clears both tags
with `0x7ffffffc` and accounts for either quoted tag in the quoted check.
This is a build-specific address example, not a stable firmware address.

## Trial stack collision

With the pointer fixed, the integral answer displayed `X³/3+C`, but opening
its steps reset the emulated calculator. A saved-state trace narrowed the
failure to a return address at `0x2017f024`: it held `0x00fac9f5` before an
interrupt and `0x80000001` afterward. A guest write watchpoint stopped at
OS PC `0x0010a92c`, which wrote `0x80000001` to that address. The original
trial callback stack ended at `0x20180000`, overlapping OS activity.

The direct-keypad diagnostic now uses a trial stack ending at `0x20170000`,
with its copied/restore span at `0x2016d000..0x20170000`. A RAM dump after
the existing guest replay found the surrounding `0x20155000..0x2017bfff`
span zero at that moment. This is evidence for an emulator experiment only:
zero bytes do not grant ownership, and later OS activity or real hardware
may use the same addresses.

## Reproduce and inspect

From the repository root with Python, Arm GNU Toolchain, the pinned OS bundle,
and sibling `ti84evo-emu` checkout:

```powershell
$env:EVO_MAIN_RAM_FILE_TRIAL='1'
$env:EVO_MAIN_RAM_RESTORE_TRIAL='1'
$env:EVO_MAIN_ARCHIVE_FILE_TRIAL='1'
python demo/flowce/probe_phase3.py --scope all --jobs 4
python demo/flowce/probe_phase3_guest.py
python demo/flowce/probe_phase3_guest.py --main-direct
python demo/flowce/probe_main_steps.py '.build/flowce/giac-guest-XXXX'
```

Use the evidence directory printed by the main-direct command for `XXXX`.
The final command tests derivative and integral Power rules separately from
the same starting guest state. It compares committed guest screenshots,
traces the original `focus_steps()` entry, reads the derivative console
history, verifies the SmartPad hook survives both return paths, and rejects
any AIRCR reset. The tested final-layout run was
`.build/flowce/giac-guest-0yd8sn8o/`; its `steps-summary.json` reported
both cases passing with zero resets. The
[steps diagnostic](steps-diagnostic.md) links the committed screenshots.

## Evidence and remaining work

The `DOUBLEVAL` requirement follows from the pinned Giac source layout and
the observed Arm values. The tagged-pointer failure and RAM overwrite were
observed in the emulator with GDB and a guest write watchpoint. The OS
bundle supplies the version and code used in that run; the current evidence
does not establish a safe callback stack or RAM allocation on hardware.

This roughly 1.77 MiB upstream-main diagnostic still has address-fixed
Archive placement, unowned `.data`/`.bss`, heap, framebuffer, scratch, and
stack regions, plus placeholder platform services. No physical calculator
ran this image. It is not the hardware installer or a 1:1 release. The
[full-port checklist](full-port-checklist.md) tracks the remaining feature,
memory, service, lifecycle, and parity work.
