---
title: FlowEVO upstream main-loop diagnostic
sidebar_position: 22
---

# FlowEVO upstream main-loop diagnostic

FlowEVO is a TI-84 Evo port of Tommy Bell's FlowCE, written by Codex under
Conner Glover's supervision. This page records the first guest execution of
the pinned standard FlowCE v2.4 `main1()` on an emulated Evo running OS
7.1.0.4421. It is a **diagnostic image**, not a working 1:1 port or an
installer for physical hardware.

## Reproduce

From the repository root, after installing the [Phase 3 build tools](phase-3.md):

```powershell
python demo/flowce/link_phase3.py --compile-all
python demo/flowce/probe_main_startup.py
python demo/flowce/probe_phase3_guest.py --main-key
```

The link-only command writes `.build/flowce/main-startup/report.json`. The
guest command writes `startup-summary.json`, `key-summary.json`, saved guest
states, console reports, and screenshots in the printed
`.build/flowce/giac-guest-*/` directory. It provisions the OS bundle,
transfers the image through guest USB storage, installs the SmartPad hook via
guest Python, and opens SmartPad from Home. The validator checks actual native
execution and guest RAM through GDB, not just a successful link.

## What ran

The audited link contains 201 upstream and support objects, including all 22
top-level C++ units, pinned Giac/uSTL/tommath objects, and the original
`main1()` entry. Three additional objects supply the guest entry, trial
runtime, and diagnostic service placeholders. The linked image is
1,682,560 bytes at `0x00e65350` in the recorded run. A native instruction
trace reaches `_Z5main1v`; its fiber then reaches the blocking `GetKey()`
wait. One calculator key reaches the guest callback, resumes that fiber,
returns from `GetKey()`, and enters the upstream `Console_GetLine()` before
waiting for another key. The recorded run in
`.build/flowce/giac-guest-wz2tn36p/` has one returned key and one guest key
event. The initial [splash image](evidence/flowevo-splash.png) is visible in
the emulator, with FlowEVO's name and credits.

This confirms that the actual upstream main-loop instructions ran through a
guest-facing delivery path. The 30 previously unresolved platform/runtime
symbols are supplied by `phase3_main_diagnostic_stubs.c`. In particular,
settings, power, file, matrix, and equation operations are placeholders.
Two file reads returned “not found” during startup. The diagnostic build
also uses a fast splash path for the entrance, exit, and fade animations,
plus a guest timer replacement for `clock()`; those changes make the startup
trace finite and shorten the first-key transition. With the animations
enabled, the first resume took about 138 million guest cycles to reach
`Console_GetLine()`. With the fast path, the recorded transition took
855,536 cycles. Skipping these animations is a diagnostic adaptation,
not 1:1 visual behavior.

## Observed lifecycle failure

After the first key, the current image does not remain an interactive app.
The screen clears, SmartPad's callback slot becomes its original
`0x00674390`, and the trial RAM marker is cleared. `key-summary.json` records
`lifecycle_survived: false`. A guest write watchpoint shows that OS code at
`0x0047d112` writes the first byte of the callback slot while expanding a
ROM resource. At the stop, the source cursor is `0x00613323`, the destination
cursor is `0x200a75e1`, and the destination end is `0x200a7e30`. The
instruction is `strb.w r6, [r1], #1`; it wrote byte `0x90`. This is a
resource reload that overwrites the hook, not an explicit write by FlowEVO.
The emulator reported zero AIRCR system resets. Why the OS reloads that
resource after FlowEVO's key work is still unknown.

The [callback resource-reload replay](callback-resource-reload.md) captures
the firmware loader entry and the overwrite in separate saved-state runs.
A cooperative-yield variant preserves the hook after one key but reaches
an emulator `RAM Cleared` screen after the next key. This variant is also
emulator-only and does not explain the hardware first-key reset.

To repeat the write observation after `--main-key`, use the evidence directory
printed by that command:

```powershell
$e = ".build/flowce/giac-guest-<run-id>"
Copy-Item "$e/main-key-pre-reload.flash" "$e/watch.flash"
& ..\ti84evo-emu\target\release\evo-cli.exe run info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2 --flash-file "$e/watch.flash" --load-state "$e/main-key-getkey.state" --watch-write 0x200a75e0 --max-cycles 200000000
```

Trials returning `1`, returning `2`, and calling
SmartPad's original handler before the port produced the same outcome. A
control that offered the first key but returned before resuming `main1()`
kept the hook and the splash for 300 million cycles. This implicates work
after key delivery but does not isolate the failing operation. The callback's
original OS stack was restored correctly
before returning, and the fiber stack was not near exhaustion in the saved
state. The exact OS action that removes the hook is still unidentified.

The image uses trial SRAM for `.data`/`.bss` at `0x20100000`, an indexed
framebuffer at `0x200b2000`, heap up to `0x200f0000`, a fiber stack ending
at `0x20160000`, and a callback stack at `0x2017fff0`. These are **not
OS-granted allocations**. A relocation trial at `0x200f0000` failed during
startup, while one at `0x20110000` still lost the hook after the key. Neither
trial establishes safe ownership; a memory collision remains possible. The emulator
trace proves native execution of this diagnostic image; it does not establish
safe RAM ownership, persistent storage, full input/display behavior, or
physical hardware compatibility. No diagnostic package should be transferred
to a calculator.

## Next integration gates

1. Determine what triggers the OS resource reload after the first upstream
   key and find a callback registration that survives it. The separate
   [direct-keypad diagnostic](main-direct-diagnostic.md) has executed two
   calculations while retaining the hook, but it has a different lifecycle
   and a six-key input map.
2. Replace every diagnostic placeholder with a real Evo service, especially
   persistent files/settings and the key state used by menus and graphing.
3. Establish OS-backed memory ownership, relocation or a safe overlay
   strategy, bounded heap and stack use, and a hardware test package.
4. Exercise the full [parity matrix](parity-matrix.md), including editing,
   menus, graphing, Python, sessions, steps, and error recovery.
