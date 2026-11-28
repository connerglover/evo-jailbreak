---
title: Giac memory pressure trial
sidebar_position: 47
---

# Giac memory pressure trial

The full FlowEVO diagnostic originally reserved a **100 KB Newlib heap** inside
one OS-owned allocation. Ordinary calculations and `factor(X^30−1)` worked,
but `factor(X^99−1)` through the original F1 Algebra → Factor menu reset the
emulator even without an ON press. That was a port failure, not a cancellation
result.

## Fault evidence

At the 100 KB size, a guest breakpoint stopped at the supplied firmware's
secure-fault handler (`0x100bcde0`) before its reset request. The secure
fault status register was `0x48`, and the saved nonsecure instruction was a
`strd` inside `giac::gen`'s copy constructor. Its destination register was
zero. A 150 KB heap reached the same null-destination fault. The
[fault record](../../demo/flowce/evidence/flowevo-factor99-faults.json)
captures both executable hashes, allocation sizes, fault status, and saved
nonsecure instruction addresses. This is
consistent with an allocator returning null to uSTL's `memblock::reserve()`;
that code continues into a vector copy in this ARM build.

The pinned CE source includes `allocator_custom.c`, which holds an 8 KB OOM
reserve, signals `oom_interrupt()`, and serves small allocations from pools.
The ARM diagnostic instead links Newlib allocation. An opt-in bridge trial
released the reserve after a failed 848-byte request at the 100 KB size, but
the calculation still reset later. Releasing the reserve once is therefore
insufficient; the CE allocator's behavior needs a real ARM port or another
complete failure strategy. This trial is **not** a hardware-safe OOM fix.

## Larger-heap result

With **200 KB** for the Newlib heap, the same key sequence displayed the
complete factorization, then normal Quit restored usual SmartPad and released
the OS allocation with zero guest resets. The [200 KB result](../../demo/flowce/evidence/flowevo-factor99-200k.json)
identifies the executable image and the **431,044-byte** OS request. A
[250 KB run](../../demo/flowce/evidence/flowevo-factor99-250k.json) also
completed the calculation in the emulator, requesting 481,044 bytes.
These are emulator observations, not a measurement of a CE device's memory
use or an Evo hardware result. More demanding inputs can still run out of
memory, and neither larger heap has a proven graceful failure path.

## Reproduce the 200 KB result

Build the [owned XIP scanner image](xip-on-interrupt-trial.md#reproduce) with
this additional variable set before the build command:

```powershell
$env:EVO_MAIN_HEAP_BYTES_TRIAL='200000'
python demo/flowce/probe_phase3_guest.py --main-direct
python demo/flowce/validate_xip_factor_stress.py .build/flowce/giac-guest-<run-id>
```

The validator enters `X^99−1` with calculator keys, selects F1 Algebra →
Factor, checks the complete original console result, and verifies normal
Quit and OS allocation release. The default remains 100 KB when the heap
variable is absent. The optional OOM bridge can be built with
`$env:EVO_MAIN_OOM_TRIAL='1'`; it is recorded as a failed experiment, not a
release option.

The [431,044-byte bounded kit](hardware-owned-arena-431k-probe.md) can test
whether the larger OS allocation succeeds during one short callback on a
physical calculator. Even a pass would leave full-image transfer, long
sessions, and safe OOM behavior unverified.
