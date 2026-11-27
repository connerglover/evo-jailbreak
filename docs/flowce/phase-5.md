---
title: Phase 5 workflow bring-up
sidebar_position: 9
---

# FlowCE Phase 5: native workflow bring-up

**Status (2026-11-26):** The first native expression and history workflow
passed a complete guest USB → Python installer → SmartPad → native Thumb →
cleanup route in the emulator on OS 7.1.0.4421. **Phase 5 is still open.**
It does not run Giac, render FlowCE's 2D math layout, or save a session.
The owner [reported `05 pass` on hardware](hardware-results-2026-11-26.md)
and explicitly saw **ON CANCEL**.

## Reproduce the result

Use the toolchain and pinned FlowCE checkout described in
[Phase 4](phase-4.md), then run from the repository root:

```powershell
python demo/flowce/build_phase5.py
python demo/flowce/validate_phase5.py
```

The build checks FlowCE commit
`e84a621858cbcefb2637d165f119f9157f02df24` and reads its Paper palette
and `ui_tr12` font. The generated native image and transfer files are in
`.build/flowce/phase5/`. `manifest.json` records the code, data, loader,
and file hashes. The tested image has **4,720 bytes** of code and read-only
data, **120 bytes** of initialized data, and **164 bytes** of zeroed data.
Its code SHA-256 is
`3969405395c6b668f69836d62e9fffcc2dd88f53014df5a2fc87da53cd3476a9`.

The validator provisions a fresh guest, transfers `EV2DATA.8mp2`,
`EV2CODE.8mp2`, and `EV2LOAD.py` through the guest USB receiver, runs the
installer, and opens SmartPad. It types `X^2-1` with the Evo's `X,T,θ,n`,
`x²`, minus, and `1` keys. It checks the mutable expression, cursor motion,
deletion, history insertion and recall, empty Enter, ON status, changed
screen images, native instruction trace, zero resets, and second-run hook
cleanup. Every run writes states, screenshots, `typed.txt`, and `summary.json`
to a new `.build/flowce/phase5-*` directory. The
[captured entry screen](evidence/phase5-typed.png) and
[captured history screen](evidence/phase5-submitted.png) show the result.

The archived image's event callback and text insertion instructions ran at
an Archive address in the guest; the validator also checked that the
corresponding RAM string became `X^2-1`. This is native execution through
the calculator-facing delivery path, rather than Python evaluation of the
expression. On Enter, the app records an **evaluation request** and displays
`GIAC NOT LINKED`; it does not claim a result. The historical expression is
held in RAM only.

## Design and current limits

The UI is a small **new Evo workflow scaffold**, not an adapted build of
upstream `main.cc`/`focus.cc`. It uses one pinned FlowCE font and four Paper
colors, with a fixed 32-byte ASCII input and three 32-byte history slots.
Input editing works for the tested keys; selection, math templates, exact
and decimal output, settings, catalogs, and robust cancellation are absent.
The OS may repaint SmartPad between events, so the callback redraws the
whole 320×240 screen after it receives an event.

This phase exposed another relocation hazard: GCC's optimized switch emitted
absolute addresses to code in an image linked at offset zero. It reset the
guest on a typed key. The Phase 5 builder disables generated jump tables and
switch conversion for its application object; the rebuilt image passed the
same guest route. That flag is a narrow workaround, not a general relocation
format. Future application code still needs an audit for absolute pointers
into archived code or read-only data. The service objects continue to use
PC-relative code references, while mutable data uses the fixed candidate
`0x200ab000` arena.

The decisive blockers for the planned Phase 5 emulator exit are integrating
the [nine-case guest Giac evaluator](phase-3-guest.md) with the real FlowCE
editor and obtaining safe memory ownership and persistence. A separate
calculator-key [integration probe](phase-3-guest.md#calculator-key-integration-probe)
now evaluates `1+1` and displays `2`, but it is a new small UI rather than the
upstream editor. The evaluator exceeds this scaffold's prototype loader and
uses an address-fixed emulator trial layout. [Phase 4's storage audit](phase-4-storage-audit.md) found no
proven native OS call for saving a mutable session. The current scaffold
therefore has no exact-result or save/restore claim.

## Optional physical check

When the calculator is available, transfer the three files in
`.build/flowce/phase5/` to OS **7.1.0.4421** using TI Connect Evo. Run
`EV2LOAD` from Python and expect `NATIVE 42`. Quit Python and open SmartPad.
The `FLOWEVO` screen should appear. Type `X^2-1`, press Enter, and expect
the expression in **RECENT** with `GIAC NOT LINKED` below. Press Up to recall
it. Leave with **Y= / Quit**, then run `EV2LOAD` again for `NATIVE 95` to
restore SmartPad. The owner reported this checklist passing, including
**ON CANCEL**; see the [hardware results](hardware-results-2026-11-26.md).
That hardware result predates the title change from **FLOWCE EVO** to
**FLOWEVO**. The renamed image passed the emulator validator; the new title
has not been checked on hardware. The earlier hardware result does not
establish CAS or session persistence.
