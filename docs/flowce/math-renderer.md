---
title: FlowEVO 2D math renderer
sidebar_position: 17
---

# FlowEVO 2D math renderer and editor slice

The emulator now executes the pinned FlowCE `mathinput.cc` layout and
`ui_math.cc` drawing functions inside the SmartPad guest. This is a concrete
step toward the release's MathPrint display. The surrounding expression and
answer panels are still Evo integration code; FlowCE's normal console and
editing lifecycle are not running yet. A second probe now calls the pinned
`mathedit.cc` structural key handler and `mi_move()` for a fraction and its
caret.

## Reproduce

From the repository root, after the [Phase 3 prerequisites](phase-3.md):

```powershell
python demo/flowce/link_phase3.py --compile-all
python demo/flowce/probe_phase3_guest.py --flowce-math
python demo/flowce/probe_phase3_guest.py --flowce-edit
```

`--flowce-math` also enables the upstream FlowCE splash and answer stages.
The source overlay is built under `.build/flowce/phase3`; the pinned upstream
checkout is unchanged. The probe compiles `mathinput.cc` and `ui_math.cc` for
ARM, links them with native Giac, transfers the carrier over guest USB, opens
SmartPad, enters `1/2` using calculator keys, submits it, and verifies cleanup.
The editor run turns that entry into `(1)/(2)` using upstream `me_key()`, then
moves its caret left and right with upstream `mi_move()` before submission.

## Recorded emulator result

The passing image was **1,343,600 bytes** at Archive address `0x00eb7f60`.
The guest returned exact `1/2`. Its native trace reached `mi_build()` and
`ui_math_draw()` during the answer redraw. The layout contained two fraction
bar operations, one for the typed expression and one for the answer.
[The captured screen](evidence/flowevo-math-fraction.png) shows both stacked
fractions. The PNG's SHA-256 is
`1e063a73341f81339d565dd15308a6890b52223590dffa3ba7fb5ce26b6025dc`.
The trace, states, link map, and `summary.json` are in the ignored
`.build/flowce/giac-guest-jc2g4y9b/` directory. The validator also required
zero resets, distinct screen captures, and restoration of the original
SmartPad callback slot.

The editor run linked **1,346,928 bytes** at `0x00eb7260`. Guest RAM held
`(1)/(2)` after the keys `1`, divide, `2`; native Giac returned `1/2`.
The validator traced `me_key()` and `mi_move()`, observed the caret move from
position 6 left and back, found both fraction bars in the display list, and
verified SmartPad restoration. Its ignored evidence is in
`.build/flowce/giac-guest-kcszybpr/`.

This is **partial editor integration**, not the complete 2D editor. The Evo
input loop calls upstream code for slash structure and left/right caret
movement in the `--flowce-edit` probe, but most keys still use a small Evo
buffer. Other fraction templates, selection, history, and the ordinary FlowCE
console remain to be connected. The images use trial Archive and RAM addresses
found in the emulator; they are not relocation-safe installers or tested
hardware packages.
Do not transfer this diagnostic image to a physical calculator.
