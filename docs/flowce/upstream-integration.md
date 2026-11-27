---
title: FlowEVO upstream integration
sidebar_position: 16
---

# FlowEVO upstream integration

FlowEVO is a TI-84 Evo port of Tommy Bell's FlowCE, written by Codex under
the supervision of Conner Glover. FlowCE's underlying KhiCAS work by Bernard
Parisse and the upstream GPL notice remain credited in the port.

This record covers the first **upstream FlowCE UI and answer code** executed
through the Evo guest on OS 7.1.0.4421. It is an emulator result, not a full
FlowCE session or a physical install package. The pinned standard, steps-enabled
source is FlowCE v2.4 commit `e84a621858cbcefb2637d165f119f9157f02df24`.

## Reproduce

From the repository root, with the prerequisites in [Phase 3](phase-3.md):

```powershell
python demo/flowce/link_phase3.py --compile-all
python demo/flowce/probe_upstream_ui.py --all
python demo/flowce/probe_phase3_guest.py --flowce-splash --flowce-answer
```

The second command is an ARM compile audit. Inspect
`.build/flowce/upstream-ui/report.json` and the per-unit logs. **22 of 22**
top-level C++ units compile after the disposable
[startup and storage seams](startup-storage-seams.md) are applied. That count
includes optional KhiCAS + Flow code such as the program editor; it is a
build audit, not a linked-feature count.
The third command independently compiles the needed upstream units and validates
their actual guest execution.

The ARM overlay is generated under `.build/flowce/phase3/src`; the pinned source
tree is not modified. It replaces the CE-only clock and battery reads in
`focus.cc` with named Evo service hooks, the graph's eZ80 keypad scan with
service hooks, and the console's direct CE framebuffer reference with an
indexed-framebuffer hook. Those hooks are compile seams; this run does not
implement or exercise the full Focus screen, graph, or console. The probe also
uses the pinned `ui_gfx.c`, `ui_font.c`, `ui_fontdata.c`, `focus_menu.cc`,
`answer.cc`, `steps.cc`, and TI input conversion units.

The overlay also names the upstream main screen and Focus status chip
**FlowEVO**. Its About text identifies the Evo port, Tommy Bell's original
FlowCE, Codex's implementation, and Conner Glover's supervision while keeping
the upstream Giac, contributor, font, and GPL credits. All 22 units compile
with these labels. A later [diagnostic run](main-startup-diagnostic.md) reached
the upstream `main1()` and its initial screen; the About screen has not yet
been exercised in that run.

## Observed guest run

The branded combined image was **1,288,048 bytes**, linked and found at
`0x00ec5860` in the emulator Archive. Guest USB delivered its carrier; the
SmartPad hook entered the image. The native trace reached upstream
`focus_splash(int)` and all four answer stages: `answer_prepass`,
`answer_before`, `answer_after`, and `answer_print`. The splash call counter
was one, and a blue wave pixel was present in SmartPad's draw
buffer. [The captured FlowEVO splash](evidence/flowevo-splash.png) uses the
pinned FlowCE fonts, theme, wave, and `focus_splash` drawing function. A
disposable source overlay changes the wordmark, Evo subtitle, and credit
lines; the pinned upstream checkout remains unchanged. The frame is rendered
through the Evo RGB565 display adapter.
The tracked PNG has SHA-256
`defc96a7d69926af4f946416ee22793cb7fdf3852d99c00d26c5a7dc2289dd9d`.

The same session accepted calculator keys `1`, `add`, `1`, `Enter`, returned
FlowCE-formatted result `2` from native Giac, redrew the answer, and restored
the original SmartPad slot on exit. The validator requires zero guest resets,
the native traces, exact RAM output, distinct screen captures, and restoration.
The ignored `.build/flowce/giac-guest-*/summary.json`, states, PNGs, and
traces retain the repeatable evidence. The recorded passing directory is
`giac-guest-no2bbu71`.

The first splash attempt reset because upstream `ui_font.c` selected its
TI-84 Plus CE **eZ80 blitter** under `TICE`. The guest trace showed a branch
into those bytes. The ARM overlay now selects the existing portable C glyph
blitter. That failure is a concrete example of why a successful C++ compile
does not establish executable compatibility.

## Limits and next integration

The splash and answer code are genuine upstream functions, but the active
expression entry and result panels are still the small Evo integration UI.
The normal `main.cc`/`console.cc` lifecycle, 2D math editor, history, menus,
steps screens, graph views, file browser, settings, and persistent sessions
are **not** running together. A separate diagnostic image has since reached
`main1()` and one console key, but it does not survive as an interactive app.
The Evo variable and storage services still need implementations and guest
validation. The complete [parity matrix](parity-matrix.md)
has not passed.

A separate [blocking-key event bridge](../porting/flowce-event-model.md)
has now resumed a small native calculation loop across four SmartPad key
callbacks while also running FlowCE's answer stages. The later diagnostic
main-loop run enters the upstream lifecycle but cannot sustain it.

The [2D math renderer run](math-renderer.md) also executes the pinned
`mathinput.cc` and `ui_math.cc` on the guest, displaying `1/2` as stacked
fractions for input and answer. Its keyboard editor is still the small Evo
integration loop.

The indexed FlowCE framebuffer is placed in trial RAM
`[0x200b2000, 0x200c4c00)` and the trial heap starts at `0x200c4c00`.
The launcher still links to an Archive address found by transfer and uses an
experimental stack. These are emulator observations, not OS-granted memory
reservations or a relocation-safe hardware loader. **Do not transfer this
diagnostic image to a physical calculator.** Earlier owner-reported hardware
passes concern the smaller SmartPad and service probes, not this combined
FlowCE image.
