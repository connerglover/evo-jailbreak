---
title: Phase 6 feature bring-up
sidebar_position: 10
---

# FlowCE Phase 6: feature bring-up

**Status (2026-11-26):** A nine-theme color slice passed guest USB install,
SmartPad entry, native MODE events, pixel checks, and cleanup in the emulator
on OS 7.1.0.4421. The owner [reported `06 pass` on hardware](hardware-results-2026-11-26.md)
and later reported that a brief off/on retained the hook and selected
**NIGHT** theme.
**Phase 6 is not complete.**

## Reproduce the tested slice

Prepare the pinned FlowCE checkout and tools as in [Phase 4](phase-4.md),
then run from the repository root:

```powershell
python demo/flowce/build_phase6.py
python demo/flowce/validate_phase6.py
```

The builder checks FlowCE commit
`e84a621858cbcefb2637d165f119f9157f02df24`, then extracts all 24
color slots from each of the nine themes in `src/ui_gfx.c`. This scaffold
uses eight slots for its background, text, accent, card, header, and footer.
It converts the upstream RGB888 channels to the same RGB555
values that FlowCE stores on CE, and the native Evo display adapter expands
those values to RGB565. The generated values and order are in
`.build/flowce/phase6/themes.json`; the transfer files and `manifest.json`
are in that same directory. The tested ARM image has **4,884 bytes** of code
and read-only data, **624 bytes** of initialized data, and **168 bytes** of
zeroed data. Its code SHA-256 is
`cbd7751362f12b87979ffbdb5cc8e1640e72e56d81037edbf53ab5e9fbcbb373`.
The first build hit the prototype loader's former 512-byte `.data` guard.
The loader now permits up to 1,024 initialized bytes while retaining its
4 KiB arena and 3,000-byte combined data limit; the [image format guide](../building/archive-image.md)
records those bounds.

The validator repeats the [Phase 5](phase-5.md) native entry, editing,
history, and cleanup route with this new image. With `X^2-1` still in the
editor, it then sends MODE nine times. Each event must trace into the native
callback, select the next theme index in RAM, retain that expression,
and draw the expected background, accent, and card pixels. It checks Night,
Sand, Mint, Arctic, Ember, Rose, Grape, Forest, and the wrap back to Paper.
All nine screenshots must differ. The run records state files, traces,
screenshots, and `phase6-summary.json` in a fresh `.build/flowce/phase6-*`
directory. See the captured [Night](evidence/phase6-night.png) and
[Ember](evidence/phase6-ember.png) screens.
In the recorded run, the Archive image began at `0x00ffe184` and the MODE
trace entered Thumb callback `0x00ffe248`; `theme-1.txt` reported zero guest
resets. Archive placement can change with transfer layout, so the validator
calculates these addresses from each run's image and symbols.

The theme table is mutable initialized SRAM data so its pointers do not
depend on the archived code's flash address. The image is still the small
Phase 2 prototype loader format and the Phase 5 expression/history scaffold.
Theme changes last only while that hook's RAM state survives. There is no
saved setting after a fresh boot.

## Scope still open

All 24 upstream slots are present in the generated native table, but only
eight are applied to this screen. The full ramp and palette behavior,
nine-theme settings UI, and
coverage across every FlowCE screen remain open. This build does **not**
port upstream `focus_graph.cc`, `focus_steps.cc`, `answer.cc`, statistics,
probability, analysis, calculus forms, or the main `focus.cc` lifecycle.
The graph demo elsewhere in this repository uses newly written curves and
is not the standard FlowCE graph engine. The Phase 3
[guest diagnostic](phase-3-guest.md) passes nine exact cases but is not yet
integrated with this UI; [Phase 4](phase-4-storage-audit.md) still lacks a
proven native session-storage API. Those gaps block a truthful 1:1 Phase 6
result.

| Remaining subsystem | Pinned source seam | Next guest proof |
| --- | --- | --- |
| Complete themes | `ui_gfx.c` and `ui_gfx.h` define 24 slots, ramps, and nine ordered themes | Exercise all slots across console, menu, graph, and settings screens; restore a chosen theme after a fresh boot. |
| Graph and analysis | `focus_graph.cc` compiles Giac expressions to float programs; `analyze.cc` supplies key points | Graph a user-entered function, then pan, zoom, trace, and compare points and pixels with the pinned CE reference. |
| Answers and worked steps | `answer.cc`, `steps.cc`, and `focus_steps.cc` sit on Giac results | Evaluate the Phase 0 derivative case in the guest and inspect its exact result and Power rule step. |
| Statistics and probability | `focus_stats.cc` and the `focus_menu*` routes consume lists and menu state | Enter a list, run a representative statistic and distribution, save it, and restore it after boot. |

These are source-to-guest proof targets, not completed or physically validated
features. The [parity matrix](parity-matrix.md) tracks the broader 1:1 scope.

## Optional physical check

When the calculator is available, transfer `.build/flowce/phase6/EV2DATA.8mp2`,
`EV2CODE.8mp2`, and `EV2LOAD.py` to OS **7.1.0.4421**. Run `EV2LOAD` in
Python and expect `NATIVE 42`. Quit Python, open SmartPad, and press MODE
through the nine named colors, ending back at Paper. Type `X^2-1` and press
Enter; it should still show `GIAC NOT LINKED`. Leave via **Y= / Quit** and
run `EV2LOAD` again for `NATIVE 95`. Record screen photos and any difference
from the emulator. The owner reported this checklist passing; see the
[hardware results](hardware-results-2026-11-26.md). It validates this theme
slice only.
