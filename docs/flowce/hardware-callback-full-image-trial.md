---
title: Full-image callback trial for later hardware testing
sidebar_position: 29
---

# Full-image callback trial for later hardware testing

This is a **diagnostic build** for TI-84 Evo OS 7.1.0.4421, prepared for a
later calculator test. The full callback image has **not** run on physical
hardware. The earlier direct-mode FlowEVO image showed its splash, then
cleared RAM on the first key. The new runtime returns from each SmartPad
callback while waiting for a key. The owner's smaller [CALLIFE probe](hardware-callback-lifetime-probe.md)
reported `42` then a conditional `95` for one retained 32 KiB allocation;
that result does not establish the safety of this larger build.

## Files and later calculator procedure

The two files in [`deliver/FLOWCB`](../../deliver/FLOWCB/manifest.json) belong
to one tested emulator build. Check their hashes against the manifest before
transfer. `GIACTXT.8mp2` is the roughly 2 MB Archive carrier;
`XIPSCAN.py` is the small scanner/installer. **Do not run `GIACTXT` as a
Python program.**
The packaged image includes the [probability Tests-card repair](callback-probability-trial.md#tests-card-reset-and-repair).
Its nine probability screens passed the emulator replay described below.
The repaired image has not been tested on physical hardware.

1. Check that SmartPad opens its usual screen. If it does not, stop. From
   Mem Management/Delete, remove an older `GIACTXT MPY` before replacing it.
   Remove an older `XIPSCAN` program if present. The `CALLIFE` files need not
   be removed.
2. Transfer `GIACTXT.8mp2` with WebTILP as a Python module, then transfer
   `XIPSCAN.py` as a Python program. The earlier 2 MB direct-mode carrier
   transferred with WebTILP; TI Connect Evo rejected that earlier carrier.
3. Run `XIPSCAN` once. Expected: `NATIVE 42`. If it reports anything else,
   stop without opening SmartPad.
4. Quit Python and open SmartPad. Expected: FlowEVO splash. Press `5` once.
   Expected: editor. Press `1` once and check that it appears in the editor.
   If the screen freezes, turns black, or shows a reset, stop and report the
   exact screen. Do not repeat the launch.
5. From the editor, use **Y= / Quit** to quit. Expected: normal Home. Open
   SmartPad again and check its usual screen. Record the exact sequence.

This procedure is **not an automatic cold-boot installer**. A loading-screen
boot previously removed the in-RAM SmartPad hook while Archive carriers
survived. The emulator restored a saved FlowEVO session only after explicit
guest reinstall; no physical session or automatic hook recovery has been
shown for this build.

## Rebuild and validate

From the repository root on Windows, using the bundled OS 7.1.0.4421, ARM
toolchain, Python with SciPy 1.18.1, and sibling `ti84evo-emu` checkout described in the
[owned callback trial](owned-callback-fiber-trial.md):

```powershell
$env:EVO_MAIN_PIC_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_DATA_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_WORK_TRIAL='1'
$env:EVO_MAIN_XIP_RELOC_TRIAL='1'
$env:EVO_MAIN_XIP_SCAN_TRIAL='1'
$env:EVO_MAIN_HEAP_BYTES_TRIAL='200000'
$env:EVO_MAIN_RAM_FILE_TRIAL='1'
$env:EVO_MAIN_ARCHIVE_FILE_TRIAL='1'
python demo/flowce/probe_phase3_guest.py --main-fiber
$run = (Get-ChildItem .build/flowce -Directory -Filter 'giac-guest-*' |
  Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
python demo/flowce/validate_callback_owned_fiber.py $run
python demo/flowce/validate_callback_archive_script.py $run
python demo/flowce/validate_callback_math_scripts.py $run
python demo/flowce/validate_callback_math_scripts.py $run --group integer
python demo/flowce/validate_callback_math_scripts.py $run --group advanced
python demo/flowce/validate_callback_math_scripts.py $run --group applications
python demo/flowce/validate_callback_multiline_script.py $run
python demo/flowce/validate_callback_theme_archive.py $run
python demo/flowce/validate_callback_steps.py $run
python demo/flowce/validate_callback_steps_methods.py $run
python demo/flowce/validate_callback_answer_forms.py $run
python demo/flowce/validate_callback_editor_templates.py $run
python demo/flowce/validate_callback_application_cards.py $run
python demo/flowce/validate_callback_application_steps.py $run
python demo/flowce/validate_callback_application_bounds.py $run
python demo/flowce/validate_callback_application_errors.py $run
python demo/flowce/validate_callback_stats.py $run
python demo/flowce/validate_callback_probability.py $run
python demo/flowce/validate_callback_probability_suite.py $run
python demo/flowce/validate_callback_probability_parameters.py $run
python demo/flowce/validate_callback_graph_controls.py $run
python demo/flowce/validate_callback_graph_tools.py $run
python demo/flowce/validate_callback_graph_roots.py $run
python demo/flowce/validate_callback_graph_table.py $run
python demo/flowce/validate_callback_other_plots.py $run
python demo/flowce/validate_callback_field_conic.py $run
python demo/flowce/validate_callback_ode_solution.py $run
python demo/flowce/validate_callback_catalog.py $run
python demo/flowce/validate_callback_shift_tokens.py $run
python demo/flowce/validate_os_shift_meanings.py $run
python demo/flowce/package_callback_trial.py $run
```

The packager rejects a build without a passing callback and fresh-boot
replay. It locates the exact carrier whose guest flash contained the tested
image at the recorded Archive address and copies that carrier with the
tested scanner. The [manifest](../../deliver/FLOWCB/manifest.json) pins
the resulting hashes. In the emulator, the image accepted `5` and `1`,
saved typed history `1` on normal console Quit, released its OS allocation,
reopened usual SmartPad, and loaded identical session bytes after a fresh
boot and explicit scanner reinstall. A separate five-key callback replay
calculated `1+1 → 2` and saved both history rows on Quit. Another replay
opened the native `x²+1` graph and saved its history when Quit was pressed
from that viewer. The guest's Alpha+Y= route also opened F1 Algebra and
evaluated `factor(2) → 2`; the guest's 2nd+Y= route saved and quit from the
editor. The [callback File trial](callback-archive-script-trial.md) also
transferred a downloaded `2+3` script over guest USB, ran it through the
original File menu and native `do_run()`, and displayed `5`. The
[callback CAS corpus](callback-math-script-corpus.md) also matched 25
pinned host results through independent downloaded-script runs. The
[multiline callback trial](callback-multiline-script-trial.md) also ran LF
and CRLF scripts, displayed a syntax error for missing separators, recovered
with `1+1 → 2`, and quit cleanly. These menu,
script, and modified-key routes have not been checked on physical hardware
with this image. All replay stages
reported zero guest resets. Those results
do not override the earlier physical first-key RAM reset from direct mode.

The [callback theme trial](callback-theme-archive.md) saved NIGHT and PAPER
through the native menu, restored PAPER after a fresh emulator boot and
explicit scanner reinstall, and fell back to NIGHT after the newer saved
record was damaged. This does not reinstall the hook automatically after a
physical loading-screen boot.

The [callback steps trial](callback-steps-trial.md) traced the original
step viewer for one derivative and one integral, returned to the answers,
and saved both sessions on normal Quit in the emulator. The [expanded method
replay](callback-steps-methods.md) checked five more expressions, including
chain rule, product rule, and substitution, and visited every native viewer
section. These step screens and navigation remain untested on the calculator.

The [callback answer-form replay](callback-answer-forms.md) also cycles six
numeric, algebraic, trigonometric, and antiderivative result types through
TRACE/F4, returns to the original result, and saves it on Quit. These
alternative screens have not run on physical hardware with this image.

The [multi-field template replay](callback-editor-templates.md) checked
definite integral, sum, limit, base logarithm, and n-th root through the
original Math menu. All five matched pinned FlowCE host answers and quit
normally. Their key navigation and rendering remain untested on hardware.

The [callback application-card replay](callback-application-cards.md)
checked all six original calculus forms, their exact results, five decimal
forms, saved answers, and normal Quit in the emulator. Its follow-on replay
traversed 34 worked-step pages and matched the first and final reference
content for every card. A separate replay deleted and replaced each form's
upper bound and matched six pinned host results. A further replay checked
the missing-upper-bound message and recovered answer for each card. These
forms, steps, and error screens remain untested on the calculator.

The [callback statistics trial](callback-statistics-trial.md) entered two
four-value lists, displayed the expected x-summary and `y = 2x + 1` fit,
saved the lists on Quit, and restored them after a fresh emulator boot and
explicit scanner reinstall. This has not been repeated on hardware.

The [callback probability replay](callback-probability-trial.md) matched
normal, inverse-normal, and binomial values against independent calculations
through the original screens, then quit cleanly. The separate nine-case
suite checked normal, t, chi-square, binomial, and Poisson distributions,
plus Z and t intervals and tests, against SciPy. It checked nested Quit,
usual SmartPad restoration, and zero guest resets. An eleven-case edited
replay also checked Normal and Binomial parameters, region and inverse
modes, invalid-input recovery, and both Quit paths. Physical behavior and
broader input coverage remain open.

The [callback graph replay](callback-graph-controls.md) moved the original
graph viewer's pan and trace coordinates with held Right, narrowed its x
range with held `+`, and quit cleanly. This keypad polling path is still
emulator-only; no physical graph-control result is claimed.

The [callback graph-tools replay](callback-graph-tools.md) also checked a
tangent, local minimum, shaded area, and derivative overlay for `x²+1`, then
quit cleanly. These menu actions are likewise untested on the calculator.

The [callback roots replay](callback-graph-roots.md) checked zeros, a local
minimum, and a two-curve crossing after mapping SmartPad's shifted bracket
tokens. The shift-token mapping is observed in the emulator and is not yet
confirmed on physical hardware.

The [callback graph-table replay](callback-graph-table.md) also checked
one- and two-curve rows, Down/Up scrolling, normal Quit, and SmartPad
restoration. These table paths remain untested on the calculator.

The [callback polar and parametric replay](callback-other-plots.md) checked
one circle and one parabola against the earlier direct-mode graph pixels,
then quit cleanly. These plot types remain untested on the calculator.

The [callback field/conic replay](callback-field-conic.md) also checked one
slope field and one implicit circle after aligning Evo Alpha tokens with
FlowCE's lowercase first-press behavior. The mapping and graph paths are
still untested on the calculator.

The [callback ODE solution replay](callback-ode-solution.md) entered
`plotode(x)` and `(0,0)` through guest keys, traced native `solve_ode(int)`,
and matched the earlier direct-mode solution pixels. This equation and
initial point are emulator-only evidence; physical behavior and broader ODE
coverage remain open.

The [callback Catalog replay](callback-catalog.md) mapped the guest OS's
completed 2nd+0 token, opened the original Commands screen, searched `sin`,
inserted it, evaluated `sin(0) → 0`, and quit normally. This key token and
full-image workflow remain untested on the calculator.

The [shifted-key replay](callback-shift-tokens.md) checks 36 completed
2nd-key tokens, including 34 previously missing mappings and two corrected
operator meanings. It checks visible `Y1` insertion, `asin(0) → 0`, and
`sin(π/2) → 1`, plus normal Quit. The [stock Evo editor replay](os-shift-meanings.md) fixes the
physical bracket, Euler `e`, and `π` chords used by the callback. Four
observed shifted tokens remain unmapped, and none of these chords has been
checked on hardware.
