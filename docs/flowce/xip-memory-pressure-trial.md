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

The pinned `ustl/memblock.cc` checks `if (!newBlock) USTL_THROW(bad_alloc(...))`
inside `memblock::reserve()`. In this build's generated
`.build/flowce/phase3/ustl/config.h`, **`USTL_THROW(x)` expands to nothing**.
Consequently a failed `nrealloc()` can fall through to `copy_n()` with a
null destination. This source path explains the observed null write and
means that merely signaling `oom_interrupt()` cannot make this allocation
site unwind. The current `-fno-exceptions` ARM profile needs an explicit,
working allocation-failure strategy before the OOM behavior can match the
standard release.

The pinned CE source includes `allocator_custom.c`, which holds an 8 KB OOM
reserve, signals `oom_interrupt()`, and serves small allocations from pools.
The ARM diagnostic instead links Newlib allocation. An opt-in bridge trial
released the reserve after a failed 848-byte request at the 100 KB size, but
the calculation still reset later. Releasing the reserve once is therefore
insufficient; the CE allocator's behavior needs a real ARM port or another
complete failure strategy. This trial is **not** a hardware-safe OOM fix.

A second, opt-in pressure trial signaled OOM *before* Newlib exhausted its
100 KB heap. The normal calculator, menu, and graph suite passed. On the
`factor(X^99−1)` key sequence, the guard fired with **24,384 bytes** of heap
headroom, released the 8 KB reserve once, and set `oom_hit`. Execution then
reached the supplied firmware's secure-fault handler with status `0x48` and
reset. The [pressure record](../../demo/flowce/evidence/flowevo-factor99-pressure-24k.json)
contains the image hash, watched guest variables, fault status, and reset
result. This confirms the early signal occurred; it does not establish why
Giac did not unwind before the later fault. The trial remains excluded from
the hardware kit.

To reproduce that diagnostic after building the owned XIP image with a
100 KB heap, enable `$env:EVO_MAIN_OOM_TRIAL='1'` for the build and run:

```powershell
python demo/flowce/probe_phase3_guest.py --main-direct
python demo/flowce/validate_xip_oom_pressure.py .build/flowce/giac-guest-<run-id>
```

The validator enters the expression through FlowEVO's menu, stops on the
`oom_hit` write, reads the reserve and pressure counters, traces the secure
fault, then confirms the guest reset. The `EVO_MAIN_OOM_TRIAL` option is for
emulator diagnosis only.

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
variable is absent. The optional OOM bridge is recorded above as a failed
experiment, not a release option.

The [431,044-byte bounded kit](hardware-owned-arena-431k-probe.md) passed on
physical OS 7.1.0.4421 in one short callback, by the owner's report. That
leaves full-image transfer, long sessions, and safe OOM behavior unverified.
