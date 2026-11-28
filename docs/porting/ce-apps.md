---
title: Port CE apps to Evo
sidebar_position: 1
---

# Port TI-84 Plus CE apps to the TI-84 Evo

This guide describes a **source port** from a CE C/ASM application to native
Evo ARM code using this repository. It also identifies the work required for
an eventual `.8xp`, `.8xv`, or `.b84` converter. A CE package cannot run by
renaming or rewrapping its bytes: CE native code uses eZ80 instructions and CE
OS/library calls, while the tested Evo native path executes ARM Thumb code.

The practical target today is the small [ABI-1 native app SDK](../building/native-apps.md)
on Evo OS 7.1.0.4421. Large interactive ports such as FlowCE need the future
runtime in [the phased plan](../flowce/plan.md). The
[FlowCE Phase 0 baseline](../flowce/phase-0.md) shows how to
freeze a CE reference before changing code.

For CE programs built around CAS commands, the [FlowEVO script guide](native-cas-scripts.md)
documents the separate emulator-validated text path through native Giac.

## 1. Freeze the CE reference

Record the exact upstream source revision, submodule revisions, compiler and
libraries, build flags, and release package hash. Preserve the normal CE
release as the behavior oracle. Identify whether a source branch or build
variant differs from the published binary. For FlowCE, `STEPS=1` and the
default `STEPS=0` are different products; a result from one cannot establish
parity with the other. Keep a case matrix covering launch, screens, keys,
math/results, data files, errors, and quit/restart.

On the CE side, use a CE emulator or actual CE hardware for UI and OS
behavior; use upstream host tests for pure algorithms when available. Label
the origin of every expected value. A host algorithm test does not prove the
published CE application's screen or key behavior.

## 2. Inventory platform dependencies

Search the source for `ti/`, `graphx`, `fileioc`, `sys/lcd`, inline assembly,
hard-coded addresses, linker scripts, startup code, custom allocators, and
raw CE file formats. Make a separate porting task for each dependency.

FlowCE's pinned source gives concrete examples:

| CE dependency | FlowCE evidence | Evo replacement required |
| --- | --- | --- |
| CPU and ABI | `src/main.cc` uses eZ80 inline assembly and CE stack addresses | Recompile algorithms for Cortex-M33 Thumb; define ARM entry/exit and owned stack |
| Graphics | `src/ui_gfx.c` reads `lcd_Ram` and `lcd_Palette`; GraphX is used in `src/k_csdk.c` | Display service with clipping, pixel format, fonts, palette conversion, redraw ownership |
| Keys and power | `src/k_csdk.c` uses `ti/getkey.h`, `ti/getcsc.h`, and ON-latch registers | Evo event/key adapter, repeat/modifiers, cancellation, sleep/wake |
| Files and variables | `src/k_csdk.c` uses `fileioc.h` and CE `ti/vars.h` | Versioned Evo storage adapter and migration rules |
| Memory | `src/allocator_custom.c` uses the second part of CE LCD RAM as a heap | Measured Evo code/data/heap/stack budget and allocator |
| Fonts | `src/ui_font_ti.c` reads CE OS font addresses | Bundled fonts or verified Evo font service |
| Packaging | CE installer and `AppIns*.8xv` chunks in `FlowCE.b84` | New Evo image/manifest, transfer and loader; CE container is reference material |

Do not copy CE addresses into Evo code. `FLOWDEMO` contains firmware-specific
Evo drawing and callback addresses, but those are a measured prototype,
not a supported cross-app API.

## 3. Separate portable logic from device code

Keep math, parsers, game rules, and data transformations in modules without
CE headers or direct memory access. Build those modules on the computer first
and compare outputs with the pinned reference. Put drawing, events, storage,
clock, power, and allocation behind a narrow interface. Prefer explicit
pixel formats, widths, and storage encodings over machine-sized `int` or
pointer casts.

For a tiny function that needs no globals or services, the current SDK can
prove the ARM build and native call:

Set `$cross` to the `mpy-cross` path as shown in the
[build guide](../building/native-apps.md#computer-setup), then run:

```powershell
python tools/build.py sdk/example.c --output .build/SDKDEMO.py
python tools/pack_native_app.py sdk/example.c --slot 1 --name 'ANSWER C' --desc 'RETURNS 42' --mpy-cross $cross
```

This is a **porting smoke test**, not evidence that the parent CE app works.
The [FlowCE graph demo](../../demo/flowce/README.md) likewise ports one original
color-blend routine and new Evo graphing glue; it does not run FlowCE's CAS.

## 4. Replace architecture and runtime assumptions

Inspect `sizeof` and signedness assumptions, especially CE's 24-bit integer
and pointer model versus the Evo's 32-bit ARM ABI. Audit serialized records,
bit packing, alignments, function pointers, recursion/stack depth, endian
handling, floating point, and math library calls. Replace inline eZ80
assembly with portable C or ARM implementations. A source that compiles for
ARM can still be wrong if it expects CE stack, LCD, or OS state.

The present ABI-1 packer accepts **one relocation-free `.text` section** and
only a tagged integer return. It rejects the global data, external calls,
constructors, and relocations that ordinary C++ apps use. Large ports first
need the Phase 1 memory proof and Phase 2 loader: code and read-only data,
initialized `.data`, `.bss`, relocations, assets, heap/stack, constructors,
failure recovery, and a stable service interface. Do not treat the current
4 KiB SmartPad arena as the total RAM available, or the separate 32 KiB
experiment as proof of megabyte-scale execution.

The [Phase 1 XIP probe](../flowce/phase-1.md) subsequently executed a
131,062-byte archived Thumb image through SmartPad in the emulator. This
supports direct flash execution as a **candidate code path**. It did not
measure FlowCE's ARM build size or establish an app-owned data/heap arena.

## 5. Implement Evo platform adapters

Define each service by behavior and test it before wiring the full app:

- **Display:** dimensions and RGB565 or other observed format, clipping,
  drawing order, redraw timing, screen ownership, and restoration on exit.
- **Input:** every physical key, 2nd/alpha state, held and repeat events,
  ON/cancel, menu keys, and deterministic handling after wake.
- **Storage:** archived and RAM object lifecycle, names, atomic save, file
  versioning, corruption detection, and reload after a loading-screen boot.
- **Time/power:** clock, idle, suspend/resume, battery/status information when
  the source app actually uses them.
- **Memory/runtime:** bounded allocator, stack guard, failures, cleanup, and
  callbacks returning to the normal launcher.

For each adapter, record whether behavior comes from firmware inspection,
the emulator, or physical testing. Version-guard any discovered OS address.
The present SmartPad path is a hijack of an existing tile, not installation
of a new OS app tile.

The [Evo service interface](evo-services.md) and
[FlowCE Phase 4 evidence](../flowce/phase-4.md) show a tested RGB565
display and three-key slice through the guest. They also identify the
remaining input, storage, and power contracts.

## 6. Compare behavior in layers

1. Run original host tests and targeted pure-logic cases against the pinned
   upstream revision. Record failures in the reference itself.
2. Cross-build a small ARM slice and verify the object: symbols, sections,
   relocations, and disassembly.
3. Transfer through the guest-facing USB path, launch from the guest UI, and
   capture instruction traces, screen images, selected keys, and cleanup.
4. When available, repeat a short physical test on OS 7.1.0.4421 and record
   the exact screen and restart behavior. Physical checks can follow phases
   later, but emulator evidence never becomes a hardware result by inference.
5. Expand the parity matrix until every intended CE feature has an Evo result
   or an explicit difference. Compare error and cancellation paths as well
   as successful outputs.

Use [Phase 0's parity matrix](../flowce/parity-matrix.md) as a template.
The optional physical graph check is described in the
[demo instructions](../../demo/flowce/README.md).

## What a future CE binary converter would need

There are two technically different goals. **Source conversion** can reuse
the above architecture and compile portable C/C++ or translated assembly to
ARM. **Binary conversion** of an existing `.8xp`, `.8xv`, or `.b84` without
source needs a decoder for its container and CE relocations, eZ80 instruction
translation or emulation, CE OS call compatibility, graphics/input/file
behavior, and a loader with enough code/data capacity. A raw CE archive is
therefore an input for analysis, not an `EVAPP` payload.

Data files are a narrower case. The [matrix converter](../flowce/xip-matrix-archive-trial.md#record-and-packer)
decodes one ordinary-real CE `.8xm` matrix on the host and repackages its
values into FlowEVO's private Archive format. It does not translate CE
executable instructions or write a native Evo OS matrix variable.

Keep the future Evo image format independent of CE packaging: target CPU and
ABI version, required OS revision, code/data/asset sections, relocations,
entry points, checksums, and service requirements. That allows source ports
and a future converter to produce the same package once the large-app runtime
exists. ABI-1 `EVAPP` is a useful small-app target, but it cannot represent a
complete FlowCE-style application today.
