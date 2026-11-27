---
title: FlowEVO 2D math renderer
sidebar_position: 17
---

# FlowEVO 2D math renderer

The emulator now executes the pinned FlowCE `mathinput.cc` layout and
`ui_math.cc` drawing functions inside the SmartPad guest. This is a concrete
step toward the release's MathPrint display. The surrounding expression and
answer panels are still Evo integration code; FlowCE's normal console and
editing lifecycle are not running yet.

## Reproduce

From the repository root, after the [Phase 3 prerequisites](phase-3.md):

```powershell
python demo/flowce/link_phase3.py --compile-all
python demo/flowce/probe_phase3_guest.py --flowce-math
```

`--flowce-math` also enables the upstream FlowCE splash and answer stages.
The source overlay is built under `.build/flowce/phase3`; the pinned upstream
checkout is unchanged. The probe compiles `mathinput.cc` and `ui_math.cc` for
ARM, links them with native Giac, transfers the carrier over guest USB, opens
SmartPad, enters `1/2` using calculator keys, submits it, and verifies cleanup.

## Recorded emulator result

The passing image was **1,343,592 bytes** at Archive address `0x00eb7f68`.
The guest returned exact `1/2`. Its native trace reached `mi_build()` and
`ui_math_draw()` during the answer redraw. The layout contained two fraction
bar operations, one for the typed expression and one for the answer.
[The captured screen](evidence/flowevo-math-fraction.png) shows both stacked
fractions. The PNG's SHA-256 is
`1e063a73341f81339d565dd15308a6890b52223590dffa3ba7fb5ce26b6025dc`.
The trace, states, link map, and `summary.json` are in the ignored
`.build/flowce/giac-guest-hi7l92du/` directory. The validator also required
zero resets, distinct screen captures, and restoration of the original
SmartPad callback slot.

This is **display integration**, not the complete 2D editor. Key handling
still appends ASCII to a small input buffer. Fraction templates, caret
navigation, selection, history, and the ordinary FlowCE console remain to be
connected. The image uses trial Archive and RAM addresses found in the
emulator; it is not a relocation-safe installer or a tested hardware package.
Do not transfer this diagnostic image to a physical calculator.
