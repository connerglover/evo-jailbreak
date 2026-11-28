---
title: Y equation fresh-boot behavior
sidebar_position: 55
---

# Y equation fresh-boot behavior

The [native OS equation writer](xip-os-equation-export-trial.md) makes Y1
visible to Evo's USB service, Y= editor, and Graph while the calculator is
running. This emulator check asks what remains after a new boot from the same
flash with no saved RAM state.

## Result

Two independent paths created `Y1=sin(X)` on OS 7.1.0.4421. One used
FlowEVO's original `sin(X)=>y1` evaluation; the other used Evo's native Y=
editor. Before reboot, both guest USB exports had the same type-7 resource
hash and native token bytes `e43f e817 e411 0000`. A fresh guest boot from
each path's flash completed with zero resets. Guest USB then reported `NF`
for Y1 in both cases. The [checked report](../../demo/flowce/evidence/flowevo-os-equation-cold-boot.json)
records the matching in-session hashes and fresh-boot results.

| Creation path | In-session OS Y1 | Fresh guest boot from same flash |
| --- | --- | --- |
| FlowEVO original editor | `sin(X)` via OS USB, Y=, Graph | USB `NF` |
| Evo native Y= editor | `sin(X)` via OS USB | USB `NF` |

This shows that writing the observed live Y1 object does not by itself make
the equation survive this emulator's RAM-clearing boot. The native editor's
same result suggests this is an OS variable-storage behavior in the checked
sequence, rather than a failure unique to FlowEVO's writer. Explicit Archive
movement or another OS save operation was not part of either sequence.

## Reproduce

Build an image and run the `sin` case as in the
[function output guide](xip-os-equation-function-output.md#reproduce). Keep
the printed run directory and the `work_dir` from the native token probe:

```powershell
$flow='.build/flowce/giac-guest-<printed-run-id>'
$native='.build/flowce/os-equation-functions-<printed-run-id>'
python demo/flowce/validate_os_equation_persistence.py $flow $native
```

The validator checks both saved preboot USB resources, duplicates each flash,
boots a fresh OS without loading a RAM state, and requires `NF` from guest USB
for Y1. It retains disposable flash, screenshots, states, and USB logs under
its printed `.build/flowce/os-equation-persistence-*` directory.

## Porting implication

FlowEVO still needs a tested equation recovery path for a RAM-clearing boot.
The existing private `EQY*` Archive fallback preserves its own records, but
the current native writer does not also archive OS Y1. A future bridge must
define how to archive or replay the latest value without letting a stale
private record shadow a newer OS equation. This trial does not establish the
physical calculator's Y-variable persistence. The owner has reported that
the full FlowEVO image clears RAM on its first splash key, so its OS equation
writer has not run on hardware.
