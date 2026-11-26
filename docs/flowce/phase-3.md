---
title: Phase 3 ARM build evidence
sidebar_position: 6
---

# FlowCE Phase 3: ARM Giac bring-up

**Status (2026-11-26):** Cross-compile and link probe passed; **no Giac code
has executed in the Evo guest**. Physical hardware checks remain pending.
The [porting guide](../porting/giac-arm.md) gives the reproducible command and
ABI audit.

`python demo/flowce/link_phase3.py --compile-all` prepared a build-only copy
of FlowCE `e84a621858cbcefb2637d165f119f9157f02df24` and Giac
`054c86b4c7bd6b91993e096a57b17b389b50fcb5`. Arm GNU 14.2.1 compiled
**170/170** upstream translation units: 40 Giac, 11 uSTL, and 119 tommath.
The four-case `phase3_eval.cc` linked into ELF32 ARM/Thumb, entry `0x8021`,
with inert CE service placeholders. Its output files and full logs are under
ignored `.build/flowce/phase3/`. The linked ELF's SHA-256 in this run was
`911c3bed7778d3bc91e84ed9d56b94b631c371129f86fd3727d22e7c18740e46`.

| ARM ELF section | Bytes |
| --- | ---: |
| `.text` | 1,051,960 |
| `.rodata` | 109,192 |
| `.init_array` | 16 |
| `.data` | 2,036 |
| `.bss` | 3,412 |

The linked evaluator **would** compare `1+1`, `factor(x^2-1)`,
`diff(x^3,x)`, and `integrate(x,x)` against the Phase 0 host corpus, but no
result bit has been observed from ARM execution. The ELF uses default
bare-metal placement, has no Evo archive relocation or startup/heap adapter,
and cannot be installed with the current Phase 2 loader. Its data and `.bss`
alone exceed that loader's 4 KiB candidate arena. The inert link stubs resolve
the CE service references for sizing only; they do not implement Evo
display, keys, files, clock, or cancellation.

The next proof is a relocated, archive-backed Giac image that actually runs
those four calculations through the guest's SmartPad path, with exact outputs
and measured memory peaks. This cross-build is progress toward that proof,
not an emulator exit for Phase 3.
