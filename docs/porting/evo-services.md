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
| `evo4_flowce_text` | Render the pinned upstream `ui_tr12` bitmap face, including its UTF-8 math symbols, from packed two-bit pixels into four RGB565 shades. Other FlowCE faces and math layout remain to port. |
| `evo4_flowce_width` | Measure the advance width through a byte offset in that font; the Phase 5 native editor uses it to place the caret after the current input prefix. |
| `evo4_event_key` | Return bytes 2–3 of a SmartPad event when byte 0 is zero; otherwise return zero. |
| `evo4_rtc_seconds` | Read the firmware-identified RTC time-of-day register as seconds since midnight. |
| `evo4_ticks_32768` | Read the BSP's running 32,768 Hz down-counter as wrapping monotonic ticks. Subtract two unsigned results to measure elapsed time. |

The later [clock-setting trial](../flowce/xip-rtc-set-trial.md) adds an
opt-in `set_time` adapter for the full FlowEVO image. The original Config
menu wrote and read back 12:50 through the guest RTC with seconds preserved.
The write is an OS-build-specific register experiment, not a confirmed
physical calculator service.

The [opt-in battery trial](../flowce/callback-battery-trial.md) calls a
stock OS 7.1.0.4421 routine at Thumb pointer `0x001051d1` from the full
callback image. The emulator returned raw level 5, mapped to FlowCE icon
level 4, and the callback still quit and restored SmartPad normally. The
routine changes GPIO threshold outputs. A [synthetic partial-level replay](../flowce/callback-battery-trial.md#comparator-and-os-threshold-race)
then found the OS's own threshold helper changing those outputs during the
call, so its intermediate result is not reliable in the checked callback
context. Physical behavior has not been checked. A port should isolate this
private address behind its battery service boundary and obtain an OS-owned
cached level or a synchronized sampling contract before using it normally.
The [read-only cache trial](../flowce/callback-battery-cache.md) now reads the
OS power check's `0x20013600` class in an opt-in callback build. Nine fresh
emulator boots checked its 0–7 range, and the full callback lifecycle passed.
In a running-session rank-change replay, the byte stayed at its prior class
for another 2.2 billion guest cycles after a key event. The address, later
refresh conditions, and physical behavior remain private, unverified contracts.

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
application state behind a platform boundary. The validator now sends every
ordinary matrix key except Y= through the guest, with Y= tested separately
as Quit and as shifted menu keys. It also checks ON and held Down. These are
OS-processed tokens, not the raw keypad's GetCSC scan numbers. `2nd` and
`alpha` do not themselves reach the callback; the OS applies them to later
tokens. The [shifted-bracket replay](../flowce/callback-graph-roots.md)
measures two such completed tokens and maps them to FlowCE list brackets.
The [implicit-conic replay](../flowce/callback-field-conic.md) also maps
completed A–Z tokens to the lowercase letters produced by FlowCE's first
Alpha press. Uppercase entry, lock state, exact modifier flags, and idle/wake
need more work.
All of these emulator mappings need physical confirmation.

This Phase 4 adapter itself has no persistent storage API. A later
[FlowEVO diagnostic](../flowce/xip-equation-archive-trial.md) adds app owned
Archive records for sessions, themes, scripts, and Y equations in the emulator.
Those records are not Evo OS variables and the large image has not run on
hardware.
The later [equation-variable bridge](evo-equation-variables.md) writes the
observed live Evo OS Y1–Y9 objects in the emulator. Its optional Archive
mirror recovers a private FlowEVO copy after a fresh boot, with a checked
stale-copy limit.
Full compatibility for sessions, history, settings, lists, matrices,
equations, and the OS file browser still requires a guest file/variable
contract with integrity and fresh-boot checks. The Phase 4 demo's archived
code and data modules survive a fresh guest boot, but that alone does not
save mutable state. Exam state, power, and a physically verified battery
contract still need work. Do not implement these by writing
guessed OS RAM or flash structures or by treating an emulator flash file as an
on-calculator API. See the [storage boundary](../flowce/phase-4-storage-audit.md)
for the evidence and required native round-trip test. The
[Matrix A resource probe](evo-matrix-variables.md) establishes two typed OS
transfer cases in the emulator; it does not supply FlowEVO's missing native
matrix reader.

The image linker places code and read-only glyph tables together in archived
flash, but initialized state and mutable demo strings in fixed SRAM. Service
objects are compiled with `-fpic` so their read-only table references are
relative to the code location. The application object is compiled normally
for fixed SRAM addresses. The current `EVO2` header only relocates **one**
function pointer; a real SDK needs explicit relocation records for arbitrary
data pointers, assets, and multiple sections.

The build extracts `ui_tr12` from the pinned FlowCE source rather than
copying CE OS font addresses. Its bitmap originated in FlowCE's generated
font data; see the upstream font/source notices and the bundled FlowCE
license in `demo/flowce/` when redistributing a package.

For theme bring-up, `demo/flowce/build_phase6.py` reads all 24 slots from
all nine theme records in pinned `src/ui_gfx.c` and emits plain RGB555
numbers in an initialized SRAM table. The native scaffold uses `UC_BG`,
`UC_INK`, `UC_ACC`, `UC_CARD`, `UC_BAR`, `UC_BARINK`, `UC_HEAD`, and
`UC_HEADINK`. The [Phase 6 evidence](../flowce/phase-6.md) checks four
converted display pixels per theme after MODE key events. This does not
apply the remaining slots, generated ramps, or persistent theme
settings. Keep theme indices and color types at the platform boundary so
later graph, steps, and menu renderers can share a complete palette adapter.

The [Phase 5 workflow slice](../flowce/phase-5.md) uses these services to
exercise entry and history through real guest key events. Its `X,T,θ,n` and
`x²` tokens are OS-translated Evo tokens, not CE GetCSC values. The workflow
also shows why this image format needs more relocation support: an optimized
application switch produced absolute code addresses and reset the guest
until jump-table generation was disabled for that object.
