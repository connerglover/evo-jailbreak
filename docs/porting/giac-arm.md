---
title: Port a C++ CAS to Evo ARM
sidebar_position: 2
---

# Port a C++ CAS to Evo ARM: the Giac case

FlowCE v2.4 is a useful case study because it embeds Giac, uSTL, and tommath
and relies on CEdev's 24-bit eZ80 ABI. The pinned input revisions and exact
host reference outputs are in [Phase 0](../flowce/phase-0.md). This page
describes the **ARM cross-build experiment**, not a working Evo CAS install.

## Reproduce the cross-build

With the Phase 0 pinned checkout and Arm GNU 14.2.1 available, run from the
repository root:

```powershell
python demo/flowce/link_phase3.py --compile-all
arm-none-eabi-readelf -h .build/flowce/phase3/phase3_eval.elf
arm-none-eabi-size -A .build/flowce/phase3/phase3_eval.elf
```

`prepare_phase3.py` verifies both Git revisions, copies upstream Giac and
uSTL into ignored `.build/flowce/phase3/`, and changes only that copy.
`probe_phase3.py` compiles all **40 Giac C++**, **11 uSTL C++**, and **119
tommath C** files for Cortex-M33 Thumb, C++14, the steps-enabled FlowCE
profile, 16-bit tommath limbs, no exceptions or RTTI, and separate function
and data sections. It writes per-unit logs and `compile-report.json` there.
The original upstream worktree stays pinned and unmodified.

`link_phase3.py` builds `phase3_eval.cc`, which calls the upstream `gen`,
`eval`, and `print` APIs for `1+1`, factorization, differentiation, and
integration. It links with `phase3_link_stubs.cc`, whose CE display, key,
clock, and AppVar functions deliberately do nothing. The ELF is a **link and
size probe**. The separate [guest experiment](../flowce/phase-3-guest.md)
returned nine exact results, but the stubs are not an acceptable runtime
service layer for a full app.

## ABI differences discovered

| CE source assumption | ARM overlay in `prepare_phase3.py` | Further work |
| --- | --- | --- |
| `config.h` declares a 3-byte `int`; uSTL declares 3-byte pointers and `size_t`. | Sets each to 4 bytes in the copied headers. | Audit every hard-coded 24-bit range and serialized type, including Giac integer sentinels. |
| CE function pointers use bit 23 (`0x800000`) as a quoted flag and mask addresses to 23 bits. | Uses bit 31 in the ARM copy and clears the low two tag bits before dereference. | Run parser/evaluator cases to validate every quoting path and Thumb pointer. |
| CE/uSTL declares `off_t`, `size_t`, `ssize_t`, `mode_t` itself. | Uses newlib's system types in the ARM copy. | Replace newlib file and heap assumptions with Evo services. |
| CE headers supply `pid_t`, `M_PI`, and no POSIX `LINE_MAX` collision. | Adjusts the copied headers; supplies a local `strdup` equivalent. | Confirm behavior as well as compilation. |
| CE source calls UI, keyboard, clock, file, and cancellation functions directly. | Link-only stubs show the unresolved interface. | Supply real Evo adapters, preserving cancellation and error behavior. |

The ARM overlay also removes a CE-specific ON-key poll of `0xF00020` from
Giac's `control_c()` path. In the Evo guest that address produced a false
interruption for every expression; the overlay now uses only the optional
`control_c_hook`. See the [guest investigation](../flowce/phase-3-guest.md).

The [full-double investigation](../flowce/full-double-integration.md)
records a second ABI issue: compact `gen` overwrote part of an Arm `double`,
so the build now defines `DOUBLEVAL` and aligns alias and lexer layouts to
its larger value type. A compile-time check guards the symbolic alias's
member offsets; without its two padding words, `solve` called an invalid
address in the guest. A separate low-bit function tag caused the integral
parser to dereference an unaligned function object; the Evo mask now clears
both low tag bits and the high quoted bit. The original integral and steps
path passes in the guest emulator with that overlay.

This overlay is intentionally narrow. It does **not** establish that 32-bit
integer behavior is correct throughout Giac. For example, the pinned code
still contains `1<<23` immediate sentinels and 24-bit limb manipulations in
`kgen.cc`; each needs an arithmetic and serialization audit before claiming
FlowCE parity.

The later [integer boundary replay](../flowce/xip-integer-boundaries.md)
matched six pinned host results from `2^23-1` through `2^64` using the guest
File menu and native Giac. This narrows the exact-arithmetic risk for those
expressions, but does not verify the other sentinel users or serialized
layouts.

## Guest evaluator seam

The emulator-only [Phase 3 diagnostic](../flowce/phase-3-guest.md) now
exposes two native C entry points in `phase3_guest_eval.cc`:

```c
void evo_giac_init(void);
int evo_giac_eval(const char *input, char *output, unsigned capacity);
```

Initialize once after copying data, clearing `.bss`, and running static
constructors. `evo_giac_eval` accepts a NUL-terminated expression, always
NUL-terminates a nonempty output buffer, and returns its output byte count.
It returns `-1` for an invalid argument or uninitialized context and `-2`
when the output would be truncated. The nine-case guest harness exercises
this function against the pinned host corpus. A
[calculator-key UI probe](../flowce/phase-3-guest.md#calculator-key-integration-probe)
also calls it on `1+1` and displays `2`. The ABI is a bridge for the real
editor integration; its current RAM placement and CE service stubs are not
hardware-ready.

## Size and loader implications

The full-double four-expression link, with `--gc-sections`, uses
**1,128,744 bytes** of `.text`, **118,640 bytes** of `.rodata`,
**4,836 bytes** of `.data`, **6,260 bytes** of `.bss`, and **108 bytes** of
constructor pointers. The code plus read-only data is **1,247,384 bytes**;
data plus `.bss` is **11,096 bytes** before any heap or stack. These are
sections of a bare-metal link with
placeholder services, not measured peak memory on the Evo.

The [Phase 2 image prototype](../building/archive-image.md) accepts at most
262,144 code bytes and a guarded 4 KiB SRAM arena. Giac already exceeds both.
It also needs a general relocation table, archive-friendly code placement,
more constructors, a real allocator, and stack/heap capacity measurements.
Mapped flash is 16 MiB in the emulator, but that is **not** a measured free
Archive budget on physical hardware.

## Path to guest execution

1. Extend the Phase 2 image format and loader for multiple large XIP code and
   read-only sections, RAM sections, relocation records, and constructor lists.
   Keep installed archive addresses discoverable on the guest.
2. Add an app-owned RAM allocation strategy and measure startup, parsing,
   factorization, differentiation, and integration peaks. Reject or recover
   cleanly when space is unavailable.
3. Replace the link-only functions with the Evo runtime service ABI. Validate
   ON cancellation, time, files, event delivery, display ownership, and
   launcher return independently.
4. The nine-expression [guest diagnostic](../flowce/phase-3-guest.md) now
   matches [the pinned corpus](../../demo/flowce/phase0_math.tsv), traces
   native Giac entry, and cleans up SmartPad. Extend the corpus, measure peak
   memory, and test cancellation and recovery before integrating the full app.
