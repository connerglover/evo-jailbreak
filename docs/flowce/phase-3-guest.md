---
title: Phase 3 guest execution investigation
sidebar_position: 7
---

# ARM Giac guest execution investigation

**Status (2026-11-26):** The OS 7.1.0.4421 emulator archives a contiguous
1.16 MiB ARM Giac image and executes a far Thumb callback in the same carrier
through SmartPad. A separate address-linked build also enters actual Giac
evaluation code, but resets during the first expression. It has **not**
produced an exact math result. These trials are emulator-only; their RAM and
stack addresses are not hardware reservations.

## Reproduce the passing transport and XIP checks

From the repository root, with the pinned FlowCE checkout, OS bundle, sibling
emulator, Arm GNU toolchain, and MPY v5 environment prepared as in
[Phase 3](phase-3.md):

```powershell
python demo/flowce/link_phase3.py --compile-all
python demo/flowce/probe_giac_carrier.py
python demo/flowce/validate_giac_xip.py
```

The rebuilt cross-compile passed **170/170** source units. The `.text` plus
`.rodata` binary was **1,161,120 bytes**, SHA-256
`87fa3d3305b36547a5f8a89be2b4e09dcc6495a36e4a296858cdd9928bb84a6b`.
The carrier probe archived that binary at `0x00ee4830` (four-byte aligned),
found it once in flash, and found it unchanged and listed after a fresh boot.
Its `.8mp2` is a storage carrier with native bytes appended to an MPY header;
it is **not meant to be imported**. The emulator evidence is under the ignored
`.build/flowce/giac-carrier-*/` directory, including `summary.json`.

The XIP check enclosed the unchanged Giac bytes between a relative Thumb
branch and a callback. SmartPad entered the envelope at `0x00ee4818`, branched
across the 1.16 MiB image, and executed the callback at `0x00ffffbc`.
The guest trace, marker **97**, and restored SmartPad slot establish native
instruction execution at the far end of the delivered carrier. **No Giac
instructions execute in this passing XIP check.** Its `summary.json` and
per-step traces are under `.build/flowce/giac-xip-*/`.

## Direct Giac attempt and current failure

```powershell
python demo/flowce/probe_phase3_guest.py
```

The diagnostic links the four-expression evaluator at its measured Archive
address, copies initialized data to trial RAM, clears `.bss`, invokes static
constructors, and calls Giac through SmartPad. Its full image is **1,163,428
bytes** at `0x00ee3f28` in the recorded run. The emulator trace enters Giac's
`eval_VECT` and uSTL `memblock::reserve` functions. Before the ARM overlay
change, the guest completed the call but returned the same interruption error
for all four expressions. The cause was a CE-specific ON-key poll of
`0xF00020` in pinned `kglobal.cc`; the `EVO_ARM` overlay now consults only
`control_c_hook` instead. After that correction, the guest resets during the
first expression, before a result buffer is written. The probe intentionally
exits with an error when this occurs. The recorded trace is in the ignored
`.build/flowce/giac-guest-*/smartpad.txt` directory.

The attempted RAM layout is hard-coded only for this emulator investigation:
initialized data at `0x200ab000`, heap beginning at `0x200b2000`, heap limit
`0x200f0000`, and stack top `0x2017fff0`. The firmware has not granted these
regions to an app. The direct probe also assumes an Archive position found by
trial linking and guest transfer. **Do not send this diagnostic or its
carrier to a physical calculator.** The earlier small SmartPad demos have
separate owner-reported physical results; they do not validate this Giac
memory layout.

For a bounded emulator stop before a suspected instruction, the diagnostic
accepts `--break-at HEXADDRESS`, writes a state file, and reports its paths:

```powershell
python demo/flowce/probe_phase3_guest.py --break-at fd109c
```

At that first uSTL stop, GDB showed a valid flash vtable pointer and a valid
Thumb method address. It is **not yet identified as the faulting instruction**.
The reset occurs later in the first evaluation; the last traced code line
alone does not establish the cause.

## Remaining requirements

1. Capture the actual fault and correct the ARM data-layout, runtime, or
   allocator issue; obtain `2`, `(x-1)*(x+1)`, `3*x^2`, and `x^2/2` from
   Giac in the guest before closing Phase 3.
2. Replace address-fixed Archive linking with a relocatable or placement-safe
   image, and obtain OS-backed memory ownership before hardware transfer.
3. Integrate the real FlowCE lifecycle and service adapters, then run the
   [parity matrix](parity-matrix.md). The four-expression diagnostic is not a
   1:1 FlowCE interface.
