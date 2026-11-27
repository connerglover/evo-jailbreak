---
title: Phase 3 guest execution investigation
sidebar_position: 7
---

# ARM Giac guest execution investigation

**Status (2026-11-26):** The OS 7.1.0.4421 emulator archives a contiguous
1.16 MiB ARM Giac image and executes a far Thumb callback in the same carrier
through SmartPad. A separate address-linked build runs upstream Giac and
returns **all nine pinned exact results**, then restores the SmartPad slot. A
small calculator-key UI also evaluates `1+1` with the same native Giac call.
These trials are emulator-only; their RAM and stack addresses are not hardware
reservations.

## Reproduce the transport and XIP checks

From the repository root, with the pinned FlowCE checkout, OS bundle, sibling
emulator, Arm GNU toolchain, and MPY v5 environment prepared as in
[Phase 3](phase-3.md):

```powershell
python demo/flowce/link_phase3.py --compile-all
python demo/flowce/probe_giac_carrier.py
python demo/flowce/validate_giac_xip.py
```

The cross-compile passed **170/170** source units. The `.text` plus `.rodata`
binary was **1,161,480 bytes**, SHA-256
`c69c6659e906d64b423dbe0da4904831e910037bd8e98f267eb21262cae89872`.
The carrier probe archived it at `0x00ee46c8` (four-byte aligned), found it
once in flash, and found it unchanged and listed after a fresh boot. Its
`.8mp2` is a storage carrier with native bytes appended to an MPY header; it
is **not meant to be imported**. Evidence is under ignored
`.build/flowce/giac-carrier-*/`, including `summary.json`.

The XIP check enclosed the unchanged Giac bytes between a relative Thumb
branch and a callback. SmartPad entered the envelope at `0x00ee46b0`, branched
across the 1.16 MiB image, and executed the callback at `0x00ffffbc`. The
guest trace, marker **97**, and restored SmartPad slot establish native
instruction execution at the far end of the delivered carrier. **No Giac
instructions execute in this passing XIP check.** Its `summary.json` and
per-step traces are under `.build/flowce/giac-xip-*/`.

## Direct Giac evaluation

```powershell
python demo/flowce/probe_phase3_guest.py
```

The diagnostic links the nine-expression evaluator at its measured Archive
address, copies initialized data to trial RAM, clears `.bss`, invokes static
constructors, seeds uSTL's fast-vector vtable as upstream `main1()` does,
and calls Giac through SmartPad. With the current guest linker layout, the
latest regression image is **1,164,148 bytes** at
`0x00ee3c58`. The evaluator now exposes native
`evo_giac_init()` and `evo_giac_eval(input, output, capacity)` calls; the
nine-case harness uses the same function intended for a future editor. The
validator reads the guest RAM result
buffer, requires the exact strings below, checks pass mask `0x1ff`, verifies a
trace of Giac's `main`, and removes the SmartPad hook.

| Guest expression | Guest output | Pinned host output |
| --- | --- | --- |
| `1+1` | `2` | `2` |
| `factor(x^2-1)` | `(x-1)*(x+1)` | `(x-1)*(x+1)` |
| `diff(x^3,x)` | `3*x^2` | `3*x^2` |
| `integrate(x,x)` | `x^2/2` | `x^2/2` |
| `integrate(1/(x+1),x)` | `ln(abs(x+1))` | `ln(abs(x+1))` |
| `partfrac(1/(x^2-1))` | `1/2/(x-1)-1/2/(x+1)` | `1/2/(x-1)-1/2/(x+1)` |
| `solve(x^2=2,x)` | `list[-sqrt(2), sqrt(2)]` | `list[-sqrt(2), sqrt(2)]` |
| `normal((x^2-1)/(x-1))` | `x+1` | `x+1` |
| `sin(pi/2)` | `1` | `1` |

The final run's `summary.json`, `results.bin`, per-step states, and native
trace are under ignored `.build/flowce/giac-guest-*/`. This establishes the
Phase 3 emulator math proof across all nine pinned cases, not an integrated
FlowCE session.

## Calculator-key integration probe

```powershell
python demo/flowce/probe_phase3_guest.py --ui
```

The UI variant links native Giac, the Phase 4 Evo drawing service, and a
source-derived FlowCE font into a **1,167,476-byte** archived image. In the
recorded FlowEVO emulator run the image was at `0x00ee2f58`. The guest opened SmartPad,
received calculator keys `1`, `add`, `1`, and `Enter`, and called
`evo_giac_eval()` on the entered `1+1`. Guest RAM contained answer `2` and one
evaluation. The emulator traced the native evaluator call, captured distinct
screens before typing, after typing, and after evaluation, and verified normal
SmartPad restoration. See the [FlowEVO answer screen](evidence/flowevo-answer.png)
and the ignored `.build/flowce/giac-guest-*/summary.json` and trace files.

This UI is a new integration probe. It does not use upstream FlowCE's 2D
editor, focus lifecycle, menus, steps, graph engine, history, or session
storage. It does not establish 1:1 feature or visual parity.

A later [upstream integration run](upstream-integration.md) executed the real
FlowCE splash and answer pipeline in the guest, with its own screenshot and
trace checks. Its expression entry is still the small integration UI.

Three bring-up failures preceded the passing run. A CE-specific ON-key poll of
`0xF00020` caused a false interruption; the `EVO_ARM` overlay now consults
only `control_c_hook`. Omitting upstream `main1()`'s `ustl_vecteur_prolog`
initialization caused a null vtable and a guest reset in the first expression.
Finally, one side of a function-pointer equality still masked to 24 bits;
correcting it to the 31-bit Evo mask made factorization, differentiation, and
integration match the pinned host outputs. The earlier failed traces remain
in their ignored run directories for diagnosis.

The attempted RAM layout is hard-coded only for this emulator investigation:
initialized data at `0x200ab000`, heap beginning at `0x200b2000`, heap limit
`0x200f0000`, and stack top `0x2017fff0`. The firmware has not granted these
regions to an app. The direct probe also assumes an Archive position found by
trial linking and guest transfer. **Do not send this diagnostic or its
carrier to a physical calculator.** The earlier small SmartPad demos have
separate owner-reported physical results; they do not validate this Giac
memory layout.

For a bounded emulator stop, the diagnostic accepts `--break-at HEXADDRESS`
and reports the state and flash paths. The address below belongs to an older
failed image and is illustrative:

```powershell
python demo/flowce/probe_phase3_guest.py --break-at fd109c
```

## Remaining requirements

1. Replace address-fixed Archive linking with a relocatable or placement-safe
   image, and obtain OS-backed memory ownership before hardware transfer.
2. Measure guest heap and stack peaks for longer CAS workloads and test
   cancellation and low-memory recovery.
3. Replace the small integration probe with the real FlowCE lifecycle and
   service adapters, then run the [parity matrix](parity-matrix.md). The
   nine-expression diagnostic and calculator-key screen are not a 1:1 port.
