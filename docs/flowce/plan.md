---
title: Full port plan
sidebar_position: 4
---

# Phased plan: FlowEVO on the TI-84 Evo

This plan turns the [full-port checklist](full-port-checklist.md) into working
milestones. The target is the standard, steps-enabled FlowCE v2.4 release from
commit `e84a621858cbcefb2637d165f119f9157f02df24` on Evo OS
**7.1.0.4421**. KhiCAS + Flow and optional
build variants are separate follow-on targets. The first phases can change
once we measure what the Evo can actually store and execute.

Phase 0 evidence: [pinned release and host/Evo baseline](phase-0.md)
and [parity matrix](parity-matrix.md).

## How phase completion works

Each phase ends with a reproducible **host/emulator result** and a **suggested
physical test**. The physical test is intentionally **not a gate** for starting
the next phase. If the calculator is unavailable, record the phase as
`emulator validated / hardware pending`, keep its transfer files and test
instructions, and continue work that does not depend on the hardware result.
When the calculator is available, run pending tests in phase order. A hardware
failure can reopen an earlier phase. Only the final 1:1-on-hardware claim
requires all relevant physical checks to pass.

Each phase should leave one short evidence note with the upstream revision,
build commands, hashes, emulator observations, pending hardware procedure,
and known limits. No phase should treat an emulator trace as physical proof.

## Phase 0 — Freeze the target and make parity measurable

**Recorded result (2026-11-26):** Pinned v2.4 release and Giac submodule,
captured a host math corpus and test results, and repeated the native Evo
graph emulator run. See [baseline](phase-0.md) and [matrix](parity-matrix.md).
Status: **emulator validated / owner-reported graph hardware pass**
([results](hardware-results-2026-11-26.md)). The upstream math layout
host suite has one recorded failing case; it remains visible in the baseline.

**Work**

1. Pin FlowCE, `src/giac`, toolchain versions, and the published standard
   `FlowCE.b84` that serves as the reference. Record the source-documented
   steps profile and what the package cannot attest; the makefile's default
   `STEPS=0` does not match the steps-enabled product.
2. Turn the upstream feature list into a screen/key/math/file parity matrix.
   Capture reference behavior for representative calculations and UI flows
   in the CE emulator or upstream host tools.
3. Keep the existing Evo graph demo as a narrow baseline for SmartPad entry,
   screen drawing, native instruction tracing, and cleanup.

**Emulator exit:** A pinned baseline, comparison corpus, and repeatable Evo
`FLOWDEMO` run are documented. No full CAS claim is made.

**Suggested hardware test:** Run `FLOWDEMO.py`: first `NATIVE 42`, graph and
controls in SmartPad, then cleanup `NATIVE 95`. The owner reported test 00
passing; long-off behavior remains separate.

## Phase 1 — Prove a usable code and memory strategy

**Recorded result (2026-11-26):** The [Phase 1 evidence](phase-1.md)
proves emulator execution of a 131,062-byte archived Thumb image through
SmartPad, without copying that image into SRAM. A fresh boot preserved the
module but cleared the RAM hook. Direct XIP is the candidate code strategy;
app-owned data/heap/stack capacity, archive relocation, and hardware behavior
are still open. Status: **code path emulator validated / memory feasibility
and hardware pending**.

**Work**

1. Map free and reserved Evo RAM, archived storage, stack, framebuffer, and
   execution permissions under OS 7.1.0.4421. Distinguish a short standby
   cycle from the longer loading-screen boot.
2. Test code execution from mapped storage versus copying from Archive to
   RAM. Measure cache behavior and survival across Python exit and SmartPad
   events. Avoid treating the current 4 KiB arena or the 32 KiB jump probe as
   an application-capacity measurement.
3. Compare peak code, data, heap, stack, and display needs with the measured
   Evo budget. Select direct execution, full relocation, or bounded overlays.
   If no design fits safely, revise the architecture before promising a native
   1:1 port.

**Emulator exit:** A memory map, capacity measurements, and a traced prototype
for the chosen execution model. Unknown physical properties are marked.

**Suggested hardware test:** A reversible storage/execution probe with
before/after memory checks, normal quit, and long-off observation. A pending
result does not block host build and emulator work, but hardware-dependent
load addresses remain provisional.

## Phase 2 — Build the Evo application loader and ARM runtime

**Current result (2026-11-26):** A first two-part archive-backed C++ image,
native flash scanner, guarded SmartPad install/removal, and damaged-image
rejection passed in the emulator. See [Phase 2 evidence](phase-2.md) and the
[image format/build guide](../building/archive-image.md). The prototype is
not yet a general section/asset format or complete native service runtime.
The owner [reported test 02 and invalid-image rejection passing on hardware](hardware-results-2026-11-26.md);
broader recovery and long-boot checks remain pending.

**Work**

1. Define a versioned image format for multiple code/data sections, `.bss`,
   relocations, assets, OS requirement, and integrity metadata; replace the
   current result-only `EVAPP` contract for large applications.
2. Build a host packer and an on-calculator loader for archived parts. Handle
   missing/corrupt parts, partial transfer, relocation, static constructors,
   owned stack/heap, entry, exit, and rollback.
3. Provide narrow native calls for display, events, time, files, allocation,
   cancellation, and launcher return. Keep SmartPad's original callbacks and
   restoration path under explicit ownership.

**Emulator exit:** A multi-section ARM C++ sample with initialized data,
zeroed data, a constructor, allocation, and more than one archived part runs
through guest USB and exits cleanly. A bad package is rejected without
executing it.

**Suggested hardware test:** Install, run, quit, and uninstall that sample;
repeat after standby and a longer boot if convenient. This can be queued
while Phase 3's host build proceeds.

## Phase 3 — Cross-build Giac and prove exact math

**Current result (2026-11-26):** All 170 pinned Giac/uSTL/tommath source
units cross-compiled for ARM. The [guest investigation](phase-3-guest.md)
archived the 1.16 MiB Giac image, traced a far native callback, and returned
all nine pinned exact results from actual Giac execution through SmartPad.
The emulator math exit passed, including clean uninstall. Address-
fixed linking, experimental RAM ownership, broader math and memory tests,
integration, and hardware remain pending. Status: **nine-case emulator proof
validated / general loader and hardware pending**.

**Work**

1. Replace CEdev/eZ80 startup and linker assumptions with a reproducible ARM
   C/C++14 build. Port the pinned Giac, tommath, and uSTL dependencies.
2. Audit 24-bit types, pointer/size assumptions, inline eZ80 assembly,
   hard-coded CE addresses, CE custom allocator, stack reservation, static
   initialization, math and formatting runtime, and cancellation hooks.
3. Connect the smallest useful Giac entry to the new loader. Compare exact
   arithmetic, factorization, derivative, and integral outputs with upstream.
   Record memory peaks and failure behavior.

**Emulator exit:** Real upstream Giac code, compiled for ARM, evaluates those
cases inside the Evo guest and returns structured exact results. A host-only
build is progress but does not complete this phase.

**Suggested hardware test:** Run the same small corpus on the calculator,
including one long calculation cancelled with ON and one clean exit. Keep
hardware status pending if the device is unavailable.

## Phase 4 — Replace CE device services

**Current result (2026-11-26):** A [native service slice](phase-4.md) passed
guest USB install, SmartPad drawing with one original FlowCE font face,
ordinary-key mapping, shifted keys,
held-key repeat, ON, clock readings, fresh-boot Archive-carrier retention,
and cleanup in the emulator. The [service guide](../porting/evo-services.md)
documents its contract. The owner [reported the display/font/key test 04
passing on hardware](hardware-results-2026-11-26.md). Persistent user-data
storage, the remaining FlowCE fonts, lock/wake/status, and the emulator exit
remain pending.

**Work**

1. Port FlowCE's palette, drawing bands, fonts, text/math glyphs, graph
   primitives, and redraw timing to the Evo display contract. Verify colors
   and screen ownership rather than assuming the CE 8 bpp layout.
2. Map the full keyboard, 2nd/alpha/lock, held/repeat keys, F-key menus, ON,
   quit, idle wake, and buffered input onto Evo events.
3. Add a persistent file/variable adapter for sessions, history, settings,
   lists, matrices, equations, and the browser. Add clock, angle, battery,
   exam/status, and power services where FlowCE uses them.

**Emulator exit:** A service-conformance app exercises every adapter,
round-trips saved data through a fresh boot, and restores SmartPad after
normal quit and handled errors. Missing OS services remain explicit gaps.

**Suggested hardware test:** The owner reported the current keys, redraw,
and cleanup slice passing. A saved-file reboot check awaits a storage adapter;
idle/wake behavior remains open.

## Phase 5 — Bring up FlowCE's main workflow

**Current result (2026-11-26):** A [native expression/history scaffold](phase-5.md)
passed guest USB install, SmartPad key entry of `X^2-1`, cursor editing,
history recall, native Thumb tracing, and cleanup in the emulator. A separate
[calculator-key Giac probe](phase-3-guest.md#calculator-key-integration-probe)
now evaluates `1+1` and displays `2`. The [upstream integration run](upstream-integration.md)
also draws the real FlowCE splash and executes the pinned answer pipeline, but
expression entry remains a small Evo UI. A [2D renderer run](math-renderer.md)
now draws `1/2` using pinned FlowCE math layout and font code. A separate
editor probe uses pinned `mathedit.cc` for fraction structure and caret
movement, while the remaining keyboard handling still uses the small Evo
loop. Integration with the upstream
`main.cc`/`console.cc` lifecycle and session storage remains open. A separate
[event bridge](../porting/flowce-event-model.md) now proves that a blocking
native input loop can yield and resume across SmartPad callbacks in the
emulator; the real FlowCE lifecycle has not used it. A
[22-unit compile audit](startup-storage-seams.md) now includes `main.cc` and
`file.cc` via Evo service seams, but those units have not been linked or run
in the guest. The owner
[reported test 05 passing, including ON CANCEL](hardware-results-2026-11-26.md),
for this scaffold; the planned Phase 5 emulator exit remains **pending**.

The [main-loop link audit](main-link-audit.md) now includes all 22 FlowCE
C++ units and the Giac support objects. A guest-tested legacy display adapter
removed ten missing link symbols. A guest-tested
[keyboard bridge](keyboard-adapter.md) now supplies `GetKey()` across
SmartPad callbacks; the [clock bridge](clock-adapter.md) supplies RTC reads and
monotonic ticks. The [fiber service](main-fiber.md) supplies the yield path.
30 service symbols remain. `main1()` is not yet linked
or executed.

**Work**

1. Connect the actual `main.cc`/`focus.cc` lifecycle to Giac and Evo
services: start screen, 2D expression entry, evaluation, exact answer plus
decimal line, history, settings, and session restore.
2. Port the menu/catalog/search flows, math templates, Ans/ENTRY/store,
cursor selection, output layout, themes, and responsive cancellation.
3. Compare every key and screenshot in a representative end-to-end route
against standard FlowCE, including malformed input and low-memory behavior.

**Emulator exit:** A user can type a nontrivial symbolic expression on the Evo
guest, evaluate it with upstream Giac, inspect the result, save the session,
quit, and restore it. This is an integrated beta, not 1:1 parity yet.

**Suggested hardware test:** Repeat that single end-to-end route and record
screen photos, exact output, restart behavior, and any key differences.

## Phase 6 — Complete the standard release's feature set

**Current result (2026-11-26):** A [nine-theme native color slice](phase-6.md)
passed guest MODE events, source-derived palette pixel checks, and cleanup.
It carries all 24 slots from each pinned FlowCE theme and applies eight to
the Phase 5 scaffold.
The full palette/ramp behavior, steps, graph engine, calculus applications,
statistics, probability, and other standard features remain open. Status:
**partial emulator result / owner-reported theme and short-standby hardware pass**
([results](hardware-results-2026-11-26.md)).
The [upstream integration run](upstream-integration.md) now exercises the
pinned FlowCE palette, font, splash, and answer code in the guest; it does not
complete the other feature rows.

**Work**

1. Port answers and worked steps, F4 forms, suggestions, analysis, and all
standard release calculus/algebra cases.
2. Port the real graph engine: equations, parametric/polar curves, conics,
slope fields, pan/zoom/trace, key points, table, tangent/normal/osculating
circle, and areas. The present three-curve demo is not this engine.
3. Port calculus application forms, statistics, probability, all nine themes,
supported languages, history/search, and interoperability that the standard
release exposes.

**Emulator exit:** Every row in the parity matrix has a result against the
pinned CE reference. Any missing or changed behavior is listed openly; phase
completion requires the standard release's intended features to pass in the
emulator or have an agreed Evo-specific equivalent.

**Suggested hardware test:** Run a compact representative suite for each
new subsystem after it lands. These checks may be batched by subsystem when
the calculator is available.

## Phase 7 — Harden, validate, and package the full port

**Current result (updated 2026-11-27):** A [reproducible transfer kit](phase-7.md)
and [simple calculator test guide](hardware-test-guide.md) now cover the
five runnable guest slices plus a deliberately invalid image. The owner
[reported all five positive hardware checks passing](hardware-results-2026-11-26.md).
The owner also reported invalid-image rejection, repeated install/removal,
and short off/on retention of the NIGHT theme. The longer loading-screen
boot physically cleared the hook and NIGHT theme; `EV2CODE` and `EV2DATA`
remained listed in Archive. The owner reinstalled Phase 6 from those modules,
observed PAPER/empty editor, and restored usual SmartPad. A [fresh-boot Phase 6 emulator check](phase-7.md#fresh-boot-emulator-recovery)
retained the Archive carriers,
restored the ordinary SmartPad slot, and reinstalled to PAPER with an empty
editor. Full FlowCE feature parity, Giac integration, storage, and
release-candidate emulator exit are **pending**.

A later [PIC Newlib guest trial](pic-guest-trial.md) entered upstream
`main1()` from an Archive-carried SmartPad image and passed arithmetic,
factor-menu, symbolic, and graph interactions without an emulator reset.
It still uses fixed unowned RAM and placeholder services, so it is a
diagnostic result rather than the Phase 7 release candidate.
An [OS allocated PIC data trial](pic-owned-data-trial.md) then moved the
diagnostic's 96,624-byte mutable image to a firmware-returned block and
byte-checked its initialized data against the ELF relocations. Its heap,
framebuffer, stack, scratch, service gaps, and hardware behavior remain
unresolved.

Later emulator work moved the heap, framebuffer, and stack into the OS
allocation, relocated the large Archive image, and installed it through a
small [guest-side scanner](xip-scanner-trial.md). The [session](xip-archive-session-trial.md),
[theme](xip-archive-theme-trial.md), and [named-file](xip-archive-named-trial.md)
trials now restore their respective data after emulator fresh boots. The
modifier- and angle-enabled image requested 331,012 bytes; the later 200 KB
heap diagnostic now requests 431,576 bytes after the X/T/θ key correction.
Short bounded callbacks passed at 330,980 and 431,044 bytes on physical
hardware. A [431,576-byte bounded kit](hardware-owned-arena-431576-probe.md)
passes in the emulator but awaits a physical check. None of these short
callbacks establishes that the full image runs there.
The earlier full-image transfer report was corrected: that module had not
been installed. TI Connect Evo rejected it as invalid; the owner then sent
the same 2 MB module with WebTILP. The read-only
[alignment checker](hardware-xip-alignment-probe.md) returned `NATIVE 40`
and usual SmartPad, supporting one matching image at an aligned Archive
address. The first [physical launch](hardware-full-image-launch-trial.md)
reached the FlowEVO splash, but pressing a key reset RAM before the editor.
That transition is now the immediate gate.
The [single-call isolation image](hardware-splash-exit-isolation.md) bypassed
`focus_splash_exit` but the first key still cleared RAM on hardware. The
following [post-splash cleanup](hardware-post-splash-checkpoint.md) and
[first-key return](hardware-key-return-checkpoint.md) checkpoints also reset
RAM on hardware, while both pass in the emulator. A
[no-key checkpoint](hardware-no-key-checkpoint.md) removes the wait, and an
[ON-hook isolation](hardware-no-on-hook-checkpoint.md) keeps the wait but
leaves the firmware interrupt callback untouched. Both are emulator-validated
and await physical results. The first-key hardware mismatch remains the
immediate release gate.
The [full-image matrix IRQ trial](hardware-irq13-mask-trial.md) masks only
IRQ 13 while FlowEVO directly polls keys, then restores it on Quit. Its
packaged guest USB replay, first key and ON cancellation pass in the emulator;
the physical result is unknown.
The standard release's remaining platform services and feature rows are
still open.

**Work**

1. Run upstream host tests and differential CE/Evo cases for exact results,
formatting, steps, graph output, and failure paths. Add guest USB install,
archive reload, long-boot, corruption, memory-pressure, and rollback tests.
2. Stress long calculations, ON cancellation, repeated entry/exit, storage
capacity, and power transitions. Measure responsiveness and memory use on
hardware when available; fix regressions found by deferred phase tests.
3. Publish reproducible builds, source and GPL notices, install/update/remove
instructions, checksums, compatibility limits, and the final parity matrix.

**Emulator exit:** A release candidate passes all automated parity and
recovery checks with no undisclosed standard-release feature gaps.

**Suggested hardware test:** Full installation and acceptance pass on OS
7.1.0.4421, including the deferred phase checks. The project may have a
release candidate while this is pending; it cannot be called a verified 1:1
hardware port until it passes.

## Emulator accuracy alongside the port

Treat owner-reported calculator results, guest firmware traces, and emulator
behavior as separate evidence. For each physical check, replay the equivalent
guest path in the emulator and record any difference in
[the emulator correspondence log](emulator-correspondence.md). When a mismatch
has a reproducible input and an identified device or CPU path, fix the model,
add a regression, and rerun affected FlowEVO validation. Keep hardware claims
limited to what the calculator actually displayed or returned.

The current physical checks cover a short-lived 431,044-byte OS allocation,
a WebTILP transfer and native readback of the 2 MB Archive module, and the
long loading-screen boot that cleared the SmartPad hook while retaining
archived carriers. TI Connect Evo rejected the large module, so its
acceptance cannot be inferred from the emulator's guest USB path. The first
physical full-image launch reached its splash but reset RAM on the first key,
while the emulator entered the editor. The emulator's unresolved isolated
long USB GET case also needs more evidence.

## Scope after the standard release

Port **KhiCAS + Flow** separately if desired: its arrangement, spreadsheet,
program editor/debugger, and extra build switches are not part of the
standard FlowCE target. French, units, TI-look, and L2 variants also need
their own parity runs. The [checklist](full-port-checklist.md) remains the
detailed inventory behind these phases.
