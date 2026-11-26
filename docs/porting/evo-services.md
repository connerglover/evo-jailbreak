---
title: Evo display and input services
sidebar_position: 3
---

# Porting display and input to Evo

The first Phase 4 adapter lives in
`demo/flowce/phase4_services.h` and `phase4_services.c`. It is a small native
service layer for an OS 7.1.0.4421 SmartPad callback, exercised by
`demo/flowce/phase4_sample.cc.in`. The [Phase 4 evidence](../flowce/phase-4.md)
records the guest test and optional physical procedure.

| Function | Contract in this prototype |
| --- | --- |
| `evo4_rgb555_to_rgb565` | Expand FlowCE's five-bit RGB channels to the guest drawing buffer's RGB565 format; the green sixth bit repeats the high green bit. |
| `evo4_fill` | Fill an axis-aligned rectangle after clipping to 320×240; width or height at most zero draws nothing. |
| `evo4_line` | Draw integer endpoints with repeated clipped pixel writes. |
| `evo4_text`, `evo4_number` | Render a limited doubled 5×7 uppercase/digit font. This cannot render FlowCE's math notation or full text. |
| `evo4_event_key` | Return bytes 2–3 of a SmartPad event when byte 0 is zero; otherwise return zero. |

The service writes the OS drawing buffer at `0x2006d800`, rather than the
portrait LCD controller's raw framebuffer. The existing physical blue-line
SmartPad probe supports that drawing-buffer address on the owner's device;
the **new Phase 4 renderer and exact colors have only been checked in the
emulator**. The callback switches to an owned stack and forwards Quit to the
firmware handler at `0x006743dd`, both specific to this OS build. Other event
types are first handled by SmartPad and then cause a redraw, because the OS
may repaint over the app between key events.

For ports, keep CE palette data and Evo pixel output as separate types. Do
not reuse CE `lcd_Ram`, GraphX, keypad register, or fileioc addresses. Keep
application state behind a platform boundary; this service's three tested key
constants do not define the rest of the Evo keyboard. The emulator keypad
documentation and firmware disassembly are useful for candidate mappings,
but each key and modifier still needs a guest event test and later a physical
test. In particular, F-key menus, 2nd/alpha/lock, held/repeat, ON cancellation,
and idle/wake remain unspecified here.

There is currently **no persistent storage or clock API** in this adapter.
FlowCE's sessions, history, settings, lists, matrices, equations, and file
browser require a versioned guest file/variable interface with integrity and
fresh-boot checks. Battery/exam/status and power also require explicit
firmware-backed contracts. Do not implement these by writing guessed OS RAM
structures or by treating an emulator flash file as an on-calculator API.

The image linker places code and read-only glyph tables together in archived
flash, but initialized state and mutable demo strings in fixed SRAM. Service
objects are compiled with `-fpic` so their read-only table references are
relative to the code location. The application object is compiled normally
for fixed SRAM addresses. The current `EVO2` header only relocates **one**
function pointer; a real SDK needs explicit relocation records for arbitrary
data pointers, assets, and multiple sections.
