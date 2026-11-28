---
title: FlowEVO direct-keypad main loop
sidebar_position: 23
---

# FlowEVO direct-keypad main loop

FlowEVO is a TI-84 Evo port of Tommy Bell's FlowCE, written by Codex under
Conner Glover's supervision. This page describes an **emulator-only
diagnostic** that runs the pinned standard FlowCE v2.4 `main1()` continuously
inside the SmartPad native callback. It is the first run of the upstream
console and calculation path together, but it is not a 1:1 port or a physical
hardware installer.

## Reproduce

From the repository root with the [Phase 3 build tools](phase-3.md) and the
sibling `ti84evo-emu` checkout available:

```powershell
python demo/flowce/link_phase3.py --compile-all
python demo/flowce/probe_main_startup.py --direct-poll
python demo/flowce/probe_phase3_guest.py --main-direct
```

The last command builds an address-fixed diagnostic image, sends it through
guest USB storage, installs the SmartPad hook through guest Python, launches
SmartPad from Home, then sends three calculator-key expressions. It checks the
upstream console's RAM history rather than inferring an answer from a screen
capture. The recorded run is in ignored
`.build/flowce/giac-guest-byb1ujzq/`; its machine-readable
`startup-summary.json` and `direct-summary.json`, saved states, native trace,
and screenshots are retained there.

## Observed result

The 1,682,520-byte image executed `_Z5main1v` from Archive at `0x00e65378`.
After the SmartPad launch key dismissed the splash, the direct keypad path
accepted `1 + 1 Enter`, `2 + 3 Enter`, and `(2 + 3) * 2 Enter`. Upstream
`Line` held six records: `1+1`, `2`, `2+3`, `5`, `(2+3)*2`, `10`. The
[first answer](evidence/flowevo-main1-first.png),
[second answer](evidence/flowevo-main1-second.png), and
[third answer](evidence/flowevo-main1-third.png) were visible on the
emulated LCD. The input adapter counted 17 returned keys, including the
launch key. The SmartPad callback slot remained `0x2009c7a0`, its trial
marker remained set, and the emulator recorded zero AIRCR system resets.

The extended probe then pressed Y= in this diagnostic's F1 mapping. It
traced upstream `focus_popover()`, displayed the
[algebra menu](evidence/flowevo-f1-menu.png), selected its Factor row with
Down, Down, Enter, and showed [factor(Ans) in the editor](evidence/flowevo-factor-selected.png).
Enter evaluated it; upstream console history appended `factor(ans())` and
`10`, and the [answer screen](evidence/flowevo-factor-answer.png) showed
`10`. The callback slot still held `0x2009c7a0`. This verifies one original
menu action in the emulator, not complete F-key or menu parity.

The same run mapped the Evo X,T,θ,n key to FlowCE's `KEY_CTRL_XTT`, then
entered X, square, `+`, `1`, Enter. The upstream console retained `X^(2)+1`
and exact result `X^2+1`; the [symbolic answer](evidence/flowevo-symbolic.png)
used FlowCE's 2D renderer. Three Right presses selected the answer row's
Graph action. Enter reached upstream `focus_graph_input()` and drew the
[parabola](evidence/flowevo-parabola.png), including a checked RGB565 blue
pixel `0x22d9` at `(160,106)`, with the SmartPad hook intact. This proves one
native graph route; graph controls, additional graph types, and fidelity to
the CE screen still need comparison. A short held Right press then invoked
the upstream graph's pan loop: its `vx0` window value moved from `-10.0` to
`-9.4357367`, and the curve's blue pixel moved from `(160,106)` to
`(150,106)` in the [panned screen](evidence/flowevo-parabola-pan.png). The
adapter reads the hardware rows and paces scans with the guest 32,768 Hz
timer. This validates one pan step in the emulator; pan speed relative to the
CE release remains unmeasured.

From the same graph state, a short held `+` press changed the upstream
horizontal window from width `20.0` to `17.6`, the graph's `0.88` zoom factor;
the [zoomed screen](evidence/flowevo-parabola-zoom.png) shows the larger
curve. F1 switched to the [Trace view](evidence/flowevo-parabola-trace.png)
with `x=0, y=1`. A short held Right press moved upstream trace `tx` from
`0.0` to `0.0626959`; the [trace readout](evidence/flowevo-parabola-trace-right.png)
changed to `x=0.06`. These are emulator checks of one original function's
pan, zoom, and trace paths. Other graph types and CE visual/speed comparison
remain open.

The graph's F2 key opened the original
[Zoom menu](evidence/flowevo-graph-zoom-menu.png), with an upstream
`focus_card_list()` trace. F4 reached upstream `focus_table()` and showed the
[function table](evidence/flowevo-graph-table.png) for `X^2+1`, including
`x=0 → y=1` and `x=2 → y=5`. These are screen and native trace checks for
one function. Table navigation, other graph types, and all menu branches
remain unverified.

The [callback-driven diagnostic](main-startup-diagnostic.md) loses its hook
after the first key because an OS resource reload overwrites the callback
slot. Direct mode stays inside the native callback and polls the keypad
controller's guest-visible row registers instead of returning to the OS
between keys. This is an architectural experiment: the emulator result does
not prove that monopolizing the callback is acceptable on physical hardware.

## Implementation boundary

The keypad rows at `0x40103010..0x4010301e` and their code formula come from
the OS 7.1.0.4421 BSP's IRQ 13 scanner, as summarized in the
[Evo keypad guide](../porting/evo-keypad.md). The current
`EVO_MAIN_DIRECT_POLL` branch contains 47 candidate ordinary positions,
derived from the 46 OS callback token checks and the separately handled Y=
position, plus 2nd and alpha positions. The calculations and menu/graph run
above validate digits `1`–`3`, `+`, parentheses, `*`, Enter, X, square,
Right, Down, and the diagnostic F1 mapping through direct polling. The adapter
detects a new press only after release, translates
the position to a FlowCE code, and presents the indexed FlowCE frame before
each input wait. Y= currently uses the observed F1 token; its ordinary Quit
behavior is not reproduced. The firmware evidence supports the register
layout; this poll inside a hijacked SmartPad callback has **not** been tested
on a calculator. A later [modifier replay](xip-key-modifier-trial.md) checks
selected 2nd, alpha, lock, and case transitions in the emulator.

The image still links a diagnostic shim for 30 originally unresolved service
symbols. Most remain placeholders. Six file writes were attempted during the
first three calculations but did **not** persist data.
Settings, power, equations, matrices, the file browser, complete key behavior,
ON cancellation, normal quit, history restore, and all other parity cases
remain unresolved. Its fixed Archive position and SRAM regions are not
OS-granted; a [RAM ownership audit](main-memory-ownership.md) found thousands
of preexisting bytes in the trial `.data`/`.bss` range. An indefinite callback
also needs a tested suspend, cancellation,
and cleanup policy before hardware use. Do not transfer this diagnostic image
to physical hardware.

A separate attempt to enter graphing with the physical TRACE key from the
symbolic answer caused an emulator AIRCR reset before `focus_popover()` or
`focus_graph_input()` was reached. Its cause is unproven. The answer-row Graph
action above is the validated route.

The later [OS-owned XIP answer-form replay](xip-answer-forms-trial.md) did not
reproduce this reset. With `1/2` displayed, physical TRACE executed the
original `console_cycle_form()` instructions and changed the visible answer
to `0.5`. The earlier reset remains an observation of the fixed-RAM image,
not a demonstrated failure of the current image.

A trial remap of Y= to upstream Quit
showed the OS's `RAM Cleared` screen, so that change was reverted.
A second emulator trial mapped 2nd+Y= to upstream Quit and copied SmartPad's
observed callback return contract: `main1()` returned `1`, the native
callback wrote `0xec07` to the caller's context and returned `1`, then the
OS again showed `RAM Cleared` without an AIRCR reset. The trial code was
reverted. The saved pre-return and post-handoff states remain in ignored
`.build/flowce/giac-guest-pgds1dmd/`; the reason for the OS recovery screen
is not yet identified.

The earlier [guarded section-restore trial](main-memory-ownership.md#quit-and-ram-restore-experiments)
reached upstream lowercase `kill`, returned from `main1()`, and restored all
18,824 bytes of its fixed `.data`/`.bss` range and scratch copy to the
prelaunch values. That handoff still led to an OS-requested reset in the
emulator. The trial did not restore the heap, framebuffer, or callback stack,
and it does not identify the reset's cause.

The current expanded Quit diagnostic also preserves the trial heap through
the [observed graph high-water mark](main-memory-ownership.md#graph-heap-boundary-and-quit)
and the top callback stack, and routes later cached callbacks to SmartPad's
original handler. In the emulator, upstream `kill` returned to the normal
SmartPad screen, Y=/Quit reached the Home grid, and reopening SmartPad
displayed the same screen with the original callback slot restored. The
[Quit probe](../../demo/flowce/probe_main_quit.py) records zero AIRCR resets
for those three steps. Its scratch RAM is not OS-granted and the large image
remains untested on hardware.

## Next work

1. Validate the remaining mapped keys, 2nd and alpha semantics, ON, held keys,
   repeat, and menu controls against the upstream behavior.
2. Provide real Evo storage, settings, battery, time-setting, graph, equation,
   matrix, and lifecycle services; remove every diagnostic placeholder.
3. Establish a safe code, framebuffer, heap, and stack ownership strategy and
   a controlled exit path, then test on hardware.
4. Run the complete [parity matrix](parity-matrix.md) against the pinned
   FlowCE release, including menus, editing, graphing, steps, and persistence.
