---
title: Phase 4 device services
sidebar_position: 7
---

# FlowCE Phase 4: Evo device services

**Status (2026-11-26):** A native display and three-key input slice passed
through guest USB, Python installation, and the SmartPad tile in the emulator
on OS 7.1.0.4421. The full Phase 4 service contract is **not complete**.
Physical verification is pending while the calculator is unavailable.

## Reproduce the validated slice

From the repository root with the Arm GNU toolchain, Python/Pillow, Rust/Cargo,
the supplied OS bundle, and the sibling `../ti84evo-emu` checkout:

```powershell
if (!(Test-Path .build/FlowCE/.git)) { git clone https://github.com/tommyb3ll/FlowCE.git .build/FlowCE }
git -C .build/FlowCE fetch --tags origin v2.4
$release = Join-Path (Get-Location).Path '.build/flowce/release-src'
if (!(Test-Path $release)) { git -C .build/FlowCE worktree add --detach $release v2.4 }
python demo/flowce/build_phase4.py
python demo/flowce/validate_phase4.py
```

The builder checks FlowCE source revision
`e84a621858cbcefb2637d165f119f9157f02df24`, reads its Paper theme from
`src/ui_gfx.c`, quantizes four RGB888 colors to FlowCE RGB555, and packages
an ARM/Thumb callback with a small display adapter. The transfer files are
`.build/flowce/phase4/EV2CODE.8mp2`, `EV2DATA.8mp2`, and `EV2LOAD.py`.
`manifest.json` records sizes, hashes, and the one code pointer relocation.
In the recorded run, the archived image had 1,252 code bytes, 96 initialized
data bytes, and 24 zeroed bytes; its code SHA-256 was
`a9049ecd9f3eae13cb1990b464b9a4a7a7267ab8946c1556a6fb643d483408c2`.

The validator provisions a fresh guest, sends all three files through its USB
receive path, installs from Python, launches SmartPad, presses Down, Up, and
Enter, then removes the hook. It checks the archive code address and native
instruction trace, constructor and relocation state, event codes, changed
screenshots, four RGB pixels, zero guest resets, and restored SmartPad slot.
The run writes `summary.json`, screenshots, states, and traces to a new
`.build/flowce/phase4-*` directory. See the
[captured screen](evidence/phase4-screen.png).

| Service | Emulator evidence | Limit |
| --- | --- | --- |
| Display | 320×240 SmartPad drawing buffer at `0x2006d800`; RGB555 Paper colors converted to RGB565; rectangle, line, 5×7 text, and decimal drawing produced visible pixels | Font is a new minimal adapter, not FlowCE's font or math glyph renderer. Redraw on subsequent SmartPad events is required because the OS repaints the screen. |
| Input | Event bytes 2–3 yielded Up `0xe004`, Down `0xe005`, Enter `0xe41c`; selection and key counter changed | The remaining keys, modifiers, held/repeat, ON, and wake behavior are untested. |
| Exit | Y=/Quit event `0xe0c8` reached the original SmartPad handler; second loader run restored the original slot and cleared its arena | Other exit/error paths are untested. |
| Runtime | Archived Thumb instructions ran with initialized data, zeroed state, constructor, and a relocated callback pointer | This is the Phase 2 prototype image, not the megabyte-scale Giac runtime. |

The demo keeps mutable text strings in fixed-address `.data`; the drawing
library uses PC-relative references for its glyph tables. This split matters:
the current image places code in archive flash and data at `0x200ab000`.
A normal absolute pointer to a font table in flash would point near address
zero after archive relocation and caused an emulator reset in an earlier
probe. Compiling the entire image with `-fpic` also failed because its
generated RAM references assumed code and data moved together. The final
builder only applies that option to the drawing library. This is a limited
link strategy, not general relocation support.

## Optional physical check

When the calculator is available, use TI Connect Evo to send the three
generated files above to OS **7.1.0.4421**. Run `EV2LOAD` in Python and expect
`NATIVE 42`. Exit Python and open **SmartPad**: expect the `EVO SERVICES`
screen. Press Down, Up, and Enter; the selected row, last-key number, and count
should change. Leave with **Y= / Quit**, run `EV2LOAD` again, and expect
`NATIVE 95`; SmartPad should open normally afterward. Record any deviation
before trying a longer off/boot cycle. The guest result does not establish
physical framebuffer behavior, retention, or safety of the candidate RAM
addresses.

## Work still required for Phase 4

The [service interface guide](../porting/evo-services.md) lists the current
functions and unimplemented adapters. Phase 4's planned emulator exit still
requires FlowCE fonts and math glyphs, full keyboard and power semantics,
persistent file/variable round trips after a fresh boot, clock/status calls,
and handled-error cleanup. Phase 3 also remains open: the linked Giac image
has not run in the guest. Neither phase is a 1:1 FlowCE port.
