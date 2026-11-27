---
title: Phase 4 device services
sidebar_position: 7
---

# FlowCE Phase 4: Evo device services

**Status (2026-11-26):** A native display, keypad, and clock slice passed
through guest USB, Python installation, and the SmartPad tile in the emulator
on OS 7.1.0.4421. The owner [reported `04 pass` on hardware](hardware-results-2026-11-26.md)
for the display/font/key checklist. The full Phase 4 service contract is
**not complete**.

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
`src/ui_gfx.c`, quantizes four RGB888 colors to FlowCE RGB555, and extracts the
upstream `ui_tr12` bitmap face from `src/ui_fontdata.c`. It packages an
ARM/Thumb callback with a small display adapter. The transfer files are
`.build/flowce/phase4/EV2CODE.8mp2`, `EV2DATA.8mp2`, and `EV2LOAD.py`.
`manifest.json` records sizes, hashes, and the one code pointer relocation.
In the recorded run, the archived image had 4,040 code and read-only bytes,
100 initialized data bytes, and 292 zeroed bytes; its code SHA-256 was
`4d6292234900297edd08bbab1eead9e9abe4b69db397060490ce36bf86841595`.

The validator provisions a fresh guest, sends all three files through its USB
receive path, installs from Python, launches SmartPad, exercises the keypad,
then removes the hook. It checks the archive code address and native
instruction trace, constructor and relocation state, event codes, changed
screenshots, four RGB pixels, the upstream text and π glyph regions, zero
guest resets, and restored SmartPad slot.
It also boots again through the guest USB directory and confirms that the two
Archive carriers remain listed and the original SmartPad slot is restored.
This is **carrier retention**, not saved app state.
The run writes `summary.json`, screenshots, states, and traces to a new
`.build/flowce/phase4-*` directory. See the
[captured screen](evidence/phase4-screen.png).

| Service | Emulator evidence | Limit |
| --- | --- | --- |
| Display | 320×240 SmartPad drawing buffer at `0x2006d800`; RGB555 Paper colors converted to RGB565; rectangle, line, 5×7 text, decimal drawing, and the pinned FlowCE `ui_tr12` bitmap face produced visible pixels. The π glyph uses FlowCE's packed two-bit data. | Only one FlowCE face is ported. Its 4-shade raster data is rendered into Evo RGB565; the remaining sizes, math layout, and full font family are unported. Redraw on later SmartPad events is required because the OS repaints the screen. |
| Input | Event bytes 2–3 yielded Up `0xe004`, Down `0xe005`, Enter `0xe41c`. The validator checked all 46 other non-modifier matrix keys that do not leave SmartPad. Y= is checked as Quit, and ON yielded `0xec07`. A held Down produced nine repeated events. | `2nd` and `alpha` are handled by the OS before the callback; their effect on later tokens is observed, but lock/lowercase and wake behavior are not fully specified. The callback's other event flags varied between runs. |
| Time | Guest reads of the firmware-identified RTC and 32,768 Hz timer advanced by three seconds and 107,126 ticks in one validation run. | Only time of day and monotonic ticks are exposed. Date, alarm, battery, exam status, and sleep/wake are not implemented. |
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

The raw event log is in the demo's `.bss` and can be read from emulator save
states. One shifted-key route produced Y=/F1 token `0xe025`, while 2nd+Y=
produced `0xe02f`; both stayed in SmartPad. The normal Y= route emitted
`0xe0c8` and returned to the launcher. The full ordinary-key table and these
routes are executable assertions in `validate_phase4.py`, rather than a
generic claim that CE key codes match Evo codes.

## Optional physical check

When the calculator is available, use TI Connect Evo to send the three
generated files above to OS **7.1.0.4421**. Run `EV2LOAD` in Python and expect
`NATIVE 42`. Exit Python and open **SmartPad**: expect the `EVO SERVICES`
screen. Press Down, Up, and Enter; the selected row, last-key number, and count
should change. The `FLOWCE PAPER` title and small π on the card use the pinned
FlowCE font face. Leave with **Y= / Quit**, run `EV2LOAD` again, and expect
`NATIVE 95`; SmartPad should open normally afterward. Record any deviation
before trying a longer off/boot cycle. The guest result does not establish
exact physical pixel values, retention, or safety of the candidate RAM
addresses. The owner subsequently reported this checklist passing; see the
[hardware results](hardware-results-2026-11-26.md).

## Work still required for Phase 4

The [service interface guide](../porting/evo-services.md) lists the current
functions and unimplemented adapters. Phase 4's planned emulator exit still
requires the remaining FlowCE font faces and math layout, modifier lock/lowercase and idle/wake
semantics, persistent file/variable round trips after a fresh boot,
battery/exam/status, and handled-error cleanup. The firmware and guest USB
evidence confirm that Archive variables exist, but this work has not found a
safe native OS call to create and update one from the SmartPad callback.
Writing guessed QSPI locations would bypass the OS variable manager and is
not an app storage adapter. The [storage audit](phase-4-storage-audit.md)
records the current evidence and next proof. The Phase 3
[guest diagnostic](phase-3-guest.md) now passes nine exact cases, but its
experimental memory placement is not a storage adapter or a 1:1 FlowCE port.
