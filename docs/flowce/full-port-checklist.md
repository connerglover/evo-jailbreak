---
title: Full port checklist
sidebar_position: 5
---

# Full FlowEVO port checklist

The [phased plan](plan.md) schedules this inventory and suggests an
optional hardware check after each emulator milestone.
The [Phase 1 XIP probe](phase-1.md) supplies an emulator code-fetch strategy;
it does not settle free RAM, archive capacity, or physical execution.

## Target and evidence boundary

The target is the **standard FlowCE application** represented by the pinned
[v2.4 release source](https://github.com/tommyb3ll/FlowCE/tree/e84a621858cbcefb2637d165f119f9157f02df24)
and its published `FlowCE.b84`, on a TI-84 Evo running OS **7.1.0.4421**.
“1:1” means the same supported calculations, results, steps, editing,
graphics, keys, settings, saved state, and user-visible failure behavior,
within documented differences forced by the Evo platform. It does **not**
mean executing the CE `.b84` bytes. The separate **KhiCAS + Flow** application
and build variants are called out below rather than silently included.
The standard published FlowCE build includes steps; the makefile's default
`STEPS=0` configuration is therefore not an adequate parity baseline. The
[Phase 0 baseline](phase-0.md) records the source-documented steps profile
and that the binary package does not independently attest its build flags.

The v2.4 release source is `e84a621858cbcefb2637d165f119f9157f02df24`
with Giac submodule `054c86b4c7bd6b91993e096a57b17b389b50fcb5`.
The published release asset measured **1,189,847 bytes**
compressed and contained **43 `AppIns*.8xv` chunks totaling 2,801,838 bytes**
as uncompressed ZIP entries. These are CE package sizes, **not**
an ARM build-size estimate. [FlowCE's makefile](https://github.com/tommyb3ll/FlowCE/blob/e84a621858cbcefb2637d165f119f9157f02df24/makefile)
selects CEdev/eZ80, its custom allocator, a Giac submodule, GraphX, and CE
app tooling. The existing Evo `MODSHEL` runs tiny Thumb apps from a guarded
4 KiB RAM arena; `FLOWDEMO` proves one FlowCE graphics function and an Evo
input/display adapter, **not CAS execution**. The older 32 KiB jump probe
only proved that one ephemeral Python allocation was executable in the
emulator. Later [guest Giac evidence](phase-3-guest.md) verifies a
megabyte-scale Archive execution path in the emulator, and the
[upstream integration run](upstream-integration.md) executes FlowCE splash and
answer code. OS-backed RAM ownership, relocation-safe loading, and physical
execution of that large image remain open.
The [OS handle arena audit](os-arena-audit.md) shows that one 256 KiB
allocation succeeds in an emulator Home state, while copying the complete
1.77 MiB image into that arena fails. Archive XIP plus owned mutable RAM
remains a candidate, pending handle lifetime and pinning evidence.
The same audit also catches the current fixed `.bss` clearing a **live OS
object** after SmartPad launch. This layout is demonstrably unsafe in the
emulator even though selected FlowEVO paths visibly work.
An [opt-in OS-allocated stack trial](os-owned-stack-trial.md) replaces just
the callback stack in the emulator and passes steps, graph, and Quit.
It does not resolve the fixed data, heap, framebuffer, or scratch ranges.
The owner later reported the [32 KiB allocator callback probe](hardware-owned-arena-probe.md)
passing on OS 7.1.0.4421 hardware. That checks one short allocation and
release; the full-image stack and combined memory budget remain unproven.
The [position independent RAM audit](pic-relocation-audit.md) runs a tiny
relocated data sample in the guest CPU and links all current FlowCE source
units in PIC mode. A rebuilt PIC Newlib link then removed flash-to-movable-RAM
relocations from the diagnostic ELF. A later [guest trial](pic-guest-trial.md)
ran the PIC Newlib image through Archive and SmartPad. The
[OS allocated data trial](pic-owned-data-trial.md) then moved its 96,624-byte
mutable image into a firmware-returned block and byte-checked the runtime
relocation. The [OS allocated work memory trial](pic-owned-work-trial.md) then
moved the heap, indexed framebuffer, and callback stack into the same category
0 block and passed the emulator main-loop interaction set. A bounded
96,624-, 306,196-, and 330,888-byte bounded requests passed on hardware.
The corresponding full-image session, theme, and named-file paths remain
emulator-only; the named-file image with modifier and angle adapters requests
331,012 bytes. Short physical allocator probes passed at 330,980 and
431,044 bytes. Other scratch areas, stable code placement,
handle movement, hardware execution of the full image, and full platform
services remain open.
The [ON interrupt trial](xip-on-interrupt-trial.md) now counts an ON press in
native code, interrupts one timed Giac factorization, and restores the
firmware callback after Quit in the emulator. It has not run on hardware.
The [memory pressure trial](xip-memory-pressure-trial.md) found that
`factor(X^99−1)` resets the 100 and 150 KB Newlib-heap diagnostics after a
null destination reaches Giac's copy constructor. A 200 KB heap completes
that one case and cleanly quits in the emulator. The corrected-key image
requests 431,576 bytes from the OS; the earlier image requested 431,044.
The OOM bridge still reset when it signaled at 24,384 bytes of
free heap. A 60 KB guard on the 150 KB heap instead displayed **Out of
memory**, then evaluated `1+1`, completed a smaller Factor control, and quit
cleanly in the emulator. The same guard stops a Factor case that the
unguarded 200 KB image completes, so it is not a release policy. A bounded
431,044-byte hardware allocation test passed by the owner's report. That
result does not cover the current 431,576-byte request; a
[matching bounded kit](hardware-owned-arena-431576-probe.md) passes in the
emulator and awaits a physical check. General OOM safety
and full-image hardware behavior remain open.
The [owned callback comparison](callback-oom-recovery.md) now confirms the
same guarded recovery and unguarded reset through guest USB delivery and the
SmartPad callback. It also checks a calculation after OOM, saved history,
allocation release, and original SmartPad reopening. This is still one
emulator memory-pressure case, not full parity or hardware acceptance.
The [32 KB callback lifetime kit](hardware-callback-lifetime-probe.md) returned
`NATIVE 42` then conditional `NATIVE 95` on hardware, by the owner's report.
A [431,576-byte size-matched kit](hardware-callback-lifetime-431576-probe.md)
passes the same two-callback path in the emulator and awaits hardware evidence.
The [core math UI replay](xip-core-math-parity.md) now exercises eight pinned
cases. Six results match host text with the corrected lowercase X/T/θ key; partial
fractions and Solve use different display forms. The two integral screens add
`+ C`. Equation entry directly produced Solve's two roots; rational
simplification through the editor used ordinary evaluation. A later
[Archive script replay](xip-script-normal-trial.md) ran explicit `normal(...)`
through native `do_run()` and displayed `X+1` in the emulator. A
[multi-line replay](xip-script-multiline-trial.md) ran semicolon-separated
statements with LF and CRLF endings and recovered from one parser error.
Direct editor entry, broader scripts, and hardware execution remain open.

The [relocated Archive trial](xip-relocation-trial.md) ran that work image
at an Archive address 851,280 bytes below its linked base, with byte-checked
RAM and flash pointer relocation. The installer still gets the actual
Archive address from a host-side emulator scan; calculator-side discovery
was then proved by a [332-byte guest-side scanner](xip-scanner-trial.md) in
the emulator. The [combined Archive session trial](xip-archive-session-trial.md)
also survived fresh guest boots and recovered from a corrupt newest slot.
The [theme Archive trial](xip-archive-theme-trial.md) persists the original
`FocusUI` setting across emulator boots, with a separate two-slot fallback.
The [named-file trial](xip-archive-named-trial.md) saves and reopens multiple
`.xw` sessions through the original File menu after emulator fresh boots.
The [equation trial](xip-equation-archive-trial.md) exports and reimports Y1
through the original UI, including a fresh emulator boot, but uses private
FlowEVO Archive records rather than Evo OS equation variables.
The [OS equation format probe](xip-os-equation-format-probe.md) created Y1 in
the native Evo graph editor, exported its type-7 token record through guest
USB, traced the firmware name read, and directly called the firmware lookup
from two saved emulator guest states. The [native equation import trial](xip-os-equation-import-trial.md)
then sent that Y1 resource through guest USB, imported it through FlowEVO's
original File menu, and evaluated it with Giac. The
[function-token probe](xip-os-equation-function-tokens.md) then captured
`sin`, `cos`, `tan`, `ln`, and `log` from Evo's editor; all five passed
that same File menu and Giac path. Y2 and Y9 also passed, supporting the
observed Y1–Y9 name-token range; Y3–Y8 and Y0 remain untested. The token
bridge still covers only
a small observed vocabulary. A [replacement replay](xip-os-equation-import-trial.md)
confirmed that a second guest USB Y1 value superseded the first for FlowEVO's
native import. The [native equation export trial](xip-os-equation-export-trial.md)
then connected the original `=>yN` evaluation path to the Evo OS token
vector. In the emulator, each fresh Y1–Y9 slot changed from USB `NF` to a
graphable OS equation; shrinking and expanding existing Y1 equations also
passed OS USB, Y=, and Graph readback. The OS writer covers only a small
token subset; Y1 has checked square-root, fractional, pi, polynomial, and
trigonometric/logarithmic outputs. Broader equations,
deletion and hardware execution remain open. The native OS
[Archive menu check](xip-os-equation-fresh-boot.md#native-archive-menu-check)
rejected moving Y1 to Archive in the emulator. A
[fresh-boot check](xip-os-equation-fresh-boot.md) found that OS Y1 written by
FlowEVO or by Evo's native editor returns USB `NF` after a new emulator boot
from the same flash; durable OS equation storage is not yet implemented.
An [opt-in private mirror](xip-os-equation-mirror-trial.md) now recovers
FlowEVO-written Y1 and Y9 through the original File menu after fresh emulator
boots. A controlled OS replacement left that private copy stale, so it is
off by default and does not close native Y= persistence.
The [matrix import trial](xip-matrix-archive-trial.md) takes a host CSV through
guest USB into another private Archive record, then uses the original File
menu and native Giac to import and evaluate Matrix A across emulator boots.
The separate [CE `.8xm` converter](xip-matrix-archive-trial.md#record-and-packer)
accepts ordinary real matrices. The [Evo OS resource converter](xip-os-matrix-conversion.md)
accepts observed integer and packed-decimal matrix A–J tokens from guest USB
CBOR response and reaches that same original File menu and native Giac path.
The later [direct OS matrix trial](xip-native-os-matrix-trial.md) reads
archived OS-created A–I variables from native FlowEVO code in the emulator,
without host conversion, including a 10×10 A matrix. All A–I File menu routes
reimported after fresh boots. E imported but `=>e` evaluated as `undef`;
its CE behavior needs a reference. J lacks a route in the pinned standard
FlowCE menu. This path remains read-only and untested on physical hardware;
Archive deletion, compaction and other numeric types are unresolved.
The [Catalog trial](xip-catalog-search-trial.md) searches `sin`, inserts its
original template, and evaluates `sin(0)` through native Giac in the emulator.
The [full callback replay](callback-catalog.md) now reaches the same screen
through 2nd+0 after mapping the guest OS's completed token. Physical
execution of the large image remains open.
The [shifted-key audit](callback-shift-tokens.md) checks 36 completed
tokens, including `Y1` and inverse sine. The [stock Evo editor check](os-shift-meanings.md)
corrected bracket, Euler `e`, and `π` keys. Four tokens remain unmapped in
the measured subset; no physical shifted-key result is claimed.
The [read-only transfer kit](hardware-xip-transfer-probe.md) carries a
2,025,244-byte image through guest USB and hashes it from Archive in the
emulator. On physical OS 7.1.0.4421 hardware, TI Connect Evo rejected the
2 MB module; WebTILP then transferred it. The owner reported `NATIVE 40`
and usual SmartPad from the [alignment probe](hardware-xip-alignment-probe.md),
which scans and hashes the image and reports its Archive address modulo 4.
The initial `XIPCHK` success report was later withdrawn because the module
had not been installed. The [full-image launch trial](hardware-full-image-launch-trial.md)
is packaged and validated through fresh guest USB in the emulator. On the
calculator, it reached the FlowEVO splash, then a first key caused **RAM
Cleared**. Editor use and normal Quit remain unverified on hardware.
The [splash-exit isolation](hardware-splash-exit-isolation.md) removed one
native call but the first key still cleared RAM; the fault location remains
open. The [post-splash cleanup checkpoint](hardware-post-splash-checkpoint.md)
and narrower [first-key return checkpoint](hardware-key-return-checkpoint.md)
also cleared RAM on hardware. The [no-key checkpoint](hardware-no-key-checkpoint.md)
is emulator-validated and removes that physical key wait; its calculator
result is still unknown. The [ON-hook isolation](hardware-no-on-hook-checkpoint.md)
keeps the first-key wait but skips the separate interrupt hook; its emulator
replay returns normally, and its physical result is still unknown.
The [matrix IRQ isolation](hardware-irq13-mask-trial.md) instead keeps the
full image and ON callback while masking keypad IRQ 13 during direct input.
It passes first-key, ON cancellation and Quit replays in the emulator, but
has not run on the calculator.
The [owned callback ON trial](callback-on-cancellation.md) now interrupts
`factor(x^99-1)` during native Giac evaluation and restores the original ON
callback before releasing the image. The [ON integration replay](callback-on-integration.md)
also checks five step methods, six answer-form cases, and the full callback
package gate in that exact image. Its physical result is still unknown.

## 0. Feasibility gates — resolve before promising a full on-device port

- [ ] **Measure Evo memory and storage on OS 7.1.0.4421.** Determine available
  archive space, free RAM after the OS/Python/SmartPad lifecycle, reserved RAM,
  stack depth, framebuffer ownership, and whether those quantities differ on
  real hardware. Record firmware evidence and a physical readout separately.
- [ ] **Find a safe executable backing strategy.** Prove whether code can run
  from an archived object, a mapped flash region, or only copied RAM; determine
  execute permissions, cache maintenance, alignment, and what the OS rewrites.
  A few KiB of executable SRAM is insufficient for the full engine.
- [ ] **Choose and prove a large-program design.** Candidate designs are
  position-independent code in executable storage, a relocated image copied
  to sufficiently large RAM, or a bounded overlay loader with stable call
  gates. Measure peak simultaneous code, data, heap, stack, and framebuffer
  use. If none fits safely, a 1:1 native port under this hook is infeasible;
  investigate another supported launch/storage mechanism rather than assuming
  a bigger `bytearray` solves it.
- [ ] **Prove the launch lifecycle on hardware.** Map SmartPad's entry,
  event, redraw, suspend/resume, exit, error, and cleanup callbacks. Check the
  longer loading-screen boot that physically cleared the hook and theme.
  Decide how the installer runs after each cold boot. The owner observed
  `EV2CODE` and `EV2DATA` still listed in Archive and then successfully
  reinstalled the Phase 6 callback. Large-image reinstall and session
  persistence remain separate, unproven questions.

## 1. Replace the current tiny-app loader with an application runtime

- [ ] Define a **versioned Evo image format** for ARM Thumb code, read-only
  data, initialized data, zero-filled data, assets, relocations, entry points,
  dependencies, required OS version, and integrity checks. `EVAPP` ABI 1 only
  carries relocation-free `.text` and a tagged integer return value.
- [ ] Build a host linker/packer that compiles the complete C/C++ program,
  resolves symbols, emits an Evo image, splits it into transferable archived
  parts if required, and rejects overflow or unsupported relocations.
- [ ] Build a native loader that finds those parts in Archive, validates all
  lengths/checksums, allocates or maps code/data/heap/stack, applies
  relocations, initializes `.data`/`.bss`, runs C++ constructors, and transfers
  control. It must handle interrupted installation and partial transfers.
- [ ] Define native service calls for **drawing, keys, time, files, memory,
  cancellation, power, and return to the launcher**. Remove the present
  fixed-address, result-only app ABI from the FlowCE runtime path.
- [ ] Make unloading and failure safe: release owned memory, restore the
  original SmartPad callbacks and display state, preserve user files, and
  recover after a fault or reset. Add version guards for 7.1.0.4421.
- [ ] Decide what “installed” means on the Evo: SmartPad hijack plus archived
  files, a separately registered tile if one is discovered, or a manual
  installer. The CE `AppIns*.8xv` installer and `.b84` container do not provide
  an Evo native application registration format.

## 2. Make the upstream program compile and run as ARM C++

- [ ] Create a reproducible **ARM C/C++14 cross-build** pinned to this FlowCE
  commit and its `src/giac` submodule. Replace CEdev compiler/linker flags,
  eZ80 app headers, startup files, app linker script, and CE installer tools.
- [ ] Port Giac and its required `src/tommath` and `ustl` pieces together.
  Audit `TICE`, `FLOWCE`, `MP_16BIT`, `WITH_*`, `FLOWCE_STEPS`, and related
  compile switches; keep the release feature set rather than compiling a
  reduced CAS and calling it equivalent.
- [ ] Audit all **eZ80-specific C/C++ and assembly**: 24-bit `uint24_t` and
  `size_t` assumptions, pointer casts, packed layouts, integer overflow,
  inline `ld`/`call` assembly, CE OS jump-table calls, 8-bit palette pointers,
  hard-coded `0xD...`/`0xF...` addresses, and byte serialization. `main.cc`,
  `k_csdk.c`, `allocator_custom.c`, `ui_font_ti.c`, and `focus_graph.cc`
  contain concrete examples.
- [ ] Supply the ARM runtime actually required: `malloc/free`,
  `new/delete`, static initialization/destruction, `mem*`/string functions,
  floating-point math, formatting, clock/time, random numbers, stack setup,
  and the required abort/unwind path. Do not assume the Python runtime's
  allocator or libc is safely callable from a SmartPad callback.
- [ ] Replace FlowCE's CE memory allocator and stack reservation. Its
  allocator uses the second half of CE VRAM as heap and `main.cc` reserves a
  CE `userMem` stack; both are device-specific. Prove worst-case heap/stack
  usage for representative CAS calculations on Evo.
- [ ] Build a minimal **Giac smoke test on the Evo** before the UI: parse and
  evaluate exact arithmetic, a polynomial factorization, derivative, and
  integral, then return structured results through the native service ABI.
  Match the upstream output on the same inputs.

## 3. Replace every CE platform service FlowCE uses

| Service | Upstream area | Evo work needed |
| --- | --- | --- |
| Screen and palette | `ui_gfx.c`, `ui_font*.c`, `graphic.c`, `k_csdk.c` | Adapt 8 bpp palette banks, ramps, bands, fonts and scan timing to the Evo's observed RGB565 drawing buffer; determine ownership and redraw contract on hardware. |
| Keys and events | `k_csdk.c`, `focus.cc`, `focus_graph.cc`, `tiinput*` | Map every Evo key, 2nd/alpha states, repeat and held keys, F keys, ON/cancel, quit, wake, and buffered input to FlowCE's event model. Replace CE keypad registers and `os_GetCSC`. |
| Files and variables | `file.cc`, `k_csdk.c`, `main.cc` | Replace `ti_Open`/`ti_Read`/`ti_Write`, AppVars, symbol-table enumeration, lists, matrices, equations, archive/RAM moves, and file browser with an Evo storage adapter. |
| OS state | `k_csdk.c`, `focus.cc`, `main.cc` | The [angle trial](xip-angle-mode-trial.md) maps three OS 7.1.0.4421 modes in the emulator. The [RTC trial](xip-rtc-set-trial.md) drives the original clock-setting menu through an opt-in register write. The [full callback replay](callback-rtc-set.md) checks that route, readback, invalid-hour handling, and cleanup through SmartPad events. The [idle trial](xip-idle-status-trial.md) invokes upstream status refresh while waiting for a key. The [direct battery trial](callback-battery-trial.md) found an OS threshold race; the [read-only cache trial](callback-battery-cache.md) checked the OS class over nine synthetic comparator ranks and passed a callback lifecycle, but did not refresh after a running-session rank change in the tested interval. Verify these private interfaces on hardware; establish a live battery source and map minute rollover, idle shutdown, exam state, locale, and remaining calculator settings through verified Evo interfaces. |
| Cancellation and lifecycle | `main.cc`, `k_csdk.c`, Giac hooks | Keep ON interrupt responsive during long CAS work; implement suspend/resume, out-of-memory recovery, normal exit, and SmartPad restoration. |
| Device fonts | `ui_font_ti.c` | Replace CE ROM glyph-loading assembly/addresses with bundled or verified Evo glyphs; check 2D math symbols and metrics. |

The current graph demo implements only a small framebuffer/key adapter. It
does not establish a complete or stable public Evo OS API.

## 4. Restore standard FlowCE feature and interaction parity

- [ ] **Expression entry:** `mathinput*`, `mathedit*`, `tiinput*`, and
  `console.cc`: 2D fractions, exponents, roots, integrals, sums, limits,
  templates, caret movement, history selection, implicit multiplication,
  Ans, ENTRY, store, negative sign, and typed-command rewrites. The
  [standard callback replay](callback-editor-templates.md) now checks five
  multi-field Math templates with original menu and guest keys. The
  subexpression-selection editor is gated by `FLOWCE_KHICAS` in the pinned
  source and is not a standard-release requirement.
- [ ] **Core CAS:** Giac plus `main.cc`: exact arithmetic, symbolic algebra,
  equations/systems/inequalities, calculus, vectors/matrices/complex values,
  differential equations, series, precision/angle conventions, and error
  messages. Preserve FlowCE's feature flags and numeric formatting.
- [ ] **Answers and steps:** `answer.cc`, `steps.cc`, `focus_steps.cc`,
  `analyze.cc`: textbook forms, decimal line, `+ C`, `F4` alternatives,
  action suggestions, the supported step methods, and honest “no method”
  behavior where upstream has no explanation. The [callback method
  replay](callback-steps-methods.md) covers five non-Power-rule expressions,
  including chain rule, product rule, and substitution, but does not close
  the full method or hardware coverage. The [answer-form replay](callback-answer-forms.md)
  cycles decimal, factored, completed-square, trig and antiderivative-check
  alternatives through the original result screen, but not every source
  method or physical behavior.
- [ ] **Graphing:** `focus_graph.cc`, `ui_math.cc`, `graphic.c`: functions,
  equations/conics, parametric and polar curves, slope fields, pan/zoom,
  trace, roots/extrema/inflections, tangent/normal/osculating circle,
  key-point labels, table, and shaded areas. The early three hard-coded
  curves were a control/display demo. Later [native graph
  replays](xip-field-conic-graphs-trial.md) cover one case each for function,
  parametric, polar, slope field, and implicit conic paths, but do not close
  this full-feature checklist item. The [full callback graph replay](callback-graph-controls.md)
  also checks pan, zoom, and trace for `x²+1` through guest keys, with
  normal Quit. The [callback graph-tools replay](callback-graph-tools.md)
  checks tangent, local minimum, area, and derivative overlay for that same
  function. The [callback roots replay](callback-graph-roots.md) checks two
  zeros, a minimum, and a two-curve crossing. The [callback table replay](callback-graph-table.md)
  checks nine rows and Down/Up navigation for one and two curves. Physical
  held-key timing and broader function behavior remain open. The [callback
  polar and parametric replay](callback-other-plots.md) also checks one
  circle and one parabola through the full image, with plotted pixels equal
  to the earlier direct-mode references outside the changing status icon.
  The [callback field/conic replay](callback-field-conic.md) checks one
  slope field and implicit circle after correcting Alpha-letter case.
  The [callback ODE solution replay](callback-ode-solution.md) traces native
  `solve_ode(int)` for `plotode(x)` at `(0,0)` and matches its plotted pixels
  against direct mode. Other equations, initial values, and hardware are open.
- [ ] **Calculus applications:** the `focus_menu*`, `focus_graph.cc`, and
  answer/steps paths for area, volumes, arc length, surface area, average
  value, auto-found bounds, form editing, and worked solutions. The
  [six original cards](xip-application-cards.md) now match pinned host exact
  answers for one input each in the emulator; four card decimal forms and
  the Area decimal form also match. The [worked-step replay](xip-application-steps.md)
  checks each card's first and final pages, traverses every page, and checks
  all four Area pages. The [full callback replay](callback-application-cards.md)
  checks all six original forms, exact results, five decimal forms, saved
  history, normal Quit, and SmartPad restoration. Its callback step replay
  traverses 34 worked-step pages, matching the first and final direct-input
  references for every card and all four Area pages. Its edited-bound replay
  replaces the upper field in every form, with all six exact results and five
  decimal forms matching the pinned host build. Its missing-bound replay
  checks each card's native error message and recovery without an early
  history row. Broader inputs, other error paths,
  and the other cards' intervening step content remain.
- [ ] **Statistics/probability:** `focus_stats.cc` and Giac command paths:
  data entry, descriptive statistics, fits/plots, distributions, inverse
  functions, intervals, and tests that the standard release exposes. The
  [callback probability replay](callback-probability-trial.md) now checks
  default inputs for all five distributions and all four interval/test
  cards against independent SciPy values. It also fixes a null-label
  Tests-card reset in the Evo build overlay. A second callback replay checks
  edited Normal and Binomial parameters, left/right/exact region modes,
  inverse Normal modes, and invalid standard-deviation recovery. Other
  parameter sets, test alternatives, CE visuals, and hardware remain open.
- [ ] **Complete UI:** `focus.cc`, `focus_menu.cc`, `focus_catalog.cc`,
  `console.cc`, `ui_gfx.c`, `ui_font*.c`: status/home/history, five key menus,
  catalog/search, suggestions, 2D output layout, scrolling, cursor/blink,
  nine themes, transitions, and both published languages where supported.
- [ ] **State and interoperability:** history, variables, settings, themes,
  saved sessions, named files, TI data exchange, reset/restart behavior,
  backward-compatible file migration, and low-memory messages. Decide and
  document which CE file formats can be imported rather than assuming Evo
  storage names make them compatible.

The upstream [feature table and key guide](https://github.com/tommyb3ll/FlowCE/blob/e84a621858cbcefb2637d165f119f9157f02df24/README.md)
are the behavior checklist. **KhiCAS + Flow** adds its own arrangement,
spreadsheet, program editor/debugger, and related build switches; porting
that second app is additional scope. The makefile also exposes French,
units, TI-look, and L2 variants. A claim of *all repo variants* requires a
separate parity pass for each, after the standard FlowCE release works.

## 5. Validation and release gates

- [ ] Pin source, submodule, compiler, generated image, package manifests,
  and hashes. Keep FlowCE/Giac GPL notices, source and build instructions with
  any distributed derivative binary.
- [ ] Run upstream host tests for input/editor/UI and its Giac regression
  corpus; add differential Evo-vs-CE cases for exact values, formatting,
  steps, graphs, probability, and error paths. Compare feature flags as well
  as numeric results.
- [ ] Automate emulator installation through **guest USB**, archive reload,
  cold boot, native instruction traces, key playback, screenshots, file
  round-trips, memory bounds, cache/relocation checks, cancel/OOM recovery,
  and uninstall/rollback.
- [ ] Exercise the same cases on a real OS 7.1.0.4421 Evo: installation,
  long power-off/boot, normal and interrupted calculations, graph interaction,
  file persistence, battery/idle wake, repeated launch/exit, and SmartPad
  restoration. Record exact outputs and failures; emulator success alone is
  insufficient for a 1:1 hardware claim.
- [ ] Publish an explicit parity matrix against the pinned FlowCE release.
  A feature is complete only after its upstream behavior, Evo behavior,
  persistence, and physical test are recorded. A missing feature remains
  listed as missing.

## Critical path

1. **Feasibility gates 0.1–0.3:** prove where a multi-megabyte ARM program
   and its working set can live and execute on this Evo.
2. **Runtime 1–2:** load a relocated ARM C++/Giac slice and demonstrate one
   exact symbolic calculation on physical hardware.
3. **Platform 3:** replace CE screen, input, storage, power, and lifecycle
   interfaces behind stable adapters.
4. **Parity 4–5:** bring up FlowCE subsystems and compare behavior against
   upstream, then validate the finished build on hardware.

The first gate may change the entire implementation strategy. At present,
a relocatable megabyte-scale loader and OS-owned working set have run in the
emulator. The combined 2 MB image reached its native splash on physical
hardware, but the first key cleared RAM; editor use, normal Quit, and full
feature parity remain unproven there.
