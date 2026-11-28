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

## Native Archive menu check

Starting with the native Y= editor's `Y1=sin(X)`, the emulator guest opened
`2nd`+`TOGGLE` → Mem Management/Delete → Y-Vars. The menu listed Y1 as an
18-byte RAM variable. Pressing Enter on Y1 displayed **ERROR: VARIABLE** and
"Variable cannot be moved either to or from Archive." The OS did not reset.
The [checked report](../../demo/flowce/evidence/flowevo-os-equation-archive-rejection.json)
and [Y-Vars screen](evidence/os-equation-archive-yvars.png) and
[error screen](evidence/os-equation-archive-rejected.png) record the exact
route. This rules out the ordinary Y-Vars Archive toggle for this emulator
OS image. Other storage or replay routes have not been ruled out.

## Reproduce

Build an image and run the `sin` case as in the
[function output guide](xip-os-equation-function-output.md#reproduce). Keep
the printed run directory and the `work_dir` from the native token probe:

```powershell
$flow='.build/flowce/giac-guest-<printed-run-id>'
$native='.build/flowce/os-equation-functions-<printed-run-id>'
python demo/flowce/validate_os_equation_persistence.py $flow $native
python demo/flowce/validate_os_equation_archive_rejection.py $native
```

The validator checks both saved preboot USB resources, duplicates each flash,
boots a fresh OS without loading a RAM state, and requires `NF` from guest USB
for Y1. It retains disposable flash, screenshots, states, and USB logs under
its printed `.build/flowce/os-equation-persistence-*` directory.
The second validator reproduces the native OS menu error, checks the error
screen, and retains its screenshots under `.build/flowce/os-equation-archive-attempt-*`.

## Porting implication

FlowEVO still needs a tested equation recovery path for a RAM-clearing boot.
The existing private `EQY*` Archive fallback preserves its own records. An
[opt-in mirror trial](xip-os-equation-mirror-trial.md) now saves a private
FlowEVO copy after a successful native write and recovers it through the
original File menu after a fresh emulator boot. The standard native writer
does not enable that trial. The OS's Y-Vars menu
does not offer a working Archive toggle for Y1 in this emulator check. A
future bridge must define how to archive or replay the latest value without
letting a stale private record shadow a newer OS equation. This trial does not establish the
physical calculator's Y-variable persistence. The owner has reported that
the full FlowEVO image clears RAM on its first splash key, so its OS equation
writer has not run on hardware.
