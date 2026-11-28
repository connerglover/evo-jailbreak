---
title: Y equation Archive mirror trial
sidebar_position: 56
---

# Y equation Archive mirror trial

Evo's live Y1 equation disappears after a fresh emulator boot, even when it
was entered through the OS Y= editor. The native Y-Vars memory menu rejects
moving Y1 to Archive. This opt-in trial saves a FlowEVO equation as a private
`EQY1` Archive record immediately after a successful native Y1 write. The
original FlowEVO File menu already reads `EQY1` when the OS Y1 slot is empty.

## Emulator result

With `EVO_MAIN_OS_EQUATION_MIRROR_TRIAL=1`, FlowEVO evaluated
`sin(X)=>y1`. Guest USB read the exact native Y1 record, and an independent
flash parser found one CRC-valid `EQY1` record containing the FlowCE bytes
`03 00 c2 58 11`. A fresh boot from the same flash reported OS Y1 as `NF`.
After the guest installer reattached FlowEVO, the original File menu imported
`sin(x)=>y1` from the private record; pressing Enter evaluated to `sin(x)`.
All stages recorded zero guest resets. The [checked report](../../demo/flowce/evidence/flowevo-os-equation-mirror.json)
contains the resource, Archive, screen, and evaluation checks.

The same endpoint check for Y9 started with `9=>y9`, found a CRC-valid
`EQY9` record containing `01 00 39`, booted to OS Y9 `NF`, then imported
`9=>y9` through the original File menu and evaluated to `9`. The
[Y9 report](../../demo/flowce/evidence/flowevo-os-equation-mirror-y9.json)
records zero guest resets. Intermediate Y slots have not been checked for
mirror recovery.

A [stale-copy replay](../../demo/flowce/evidence/flowevo-os-equation-mirror-stale.json)
then replaced live OS Y1 with `cos(X)` through guest USB while `EQY1` still
held `sin(X)`. After a fresh boot, OS Y1 was `NF` and the original FlowEVO
File menu recovered `sin(x)=>y1`. This directly demonstrates the conflict a
default mirror would need to resolve.

![Recovered Y1 in FlowEVO's original editor](evidence/os-equation-mirror-import.png)

![Recovered Y1 evaluated by Giac](evidence/os-equation-mirror-evaluated.png)

![Recovered Y9 in FlowEVO's original editor](evidence/os-equation-mirror-y9-import.png)

## Reproduce

Use the full build flags in the [native output guide](xip-os-equation-export-trial.md#reproduce),
and add the opt-in flag before building:

```powershell
$env:EVO_MAIN_OS_EQUATION_MIRROR_TRIAL='1'
python demo/flowce/probe_phase3_guest.py --main-direct
$run='.build/flowce/giac-guest-<printed-run-id>'
python demo/flowce/validate_os_equation_export.py $run --case sin
python demo/flowce/validate_os_equation_mirror.py $run
python demo/flowce/validate_os_equation_export.py $run --case new --slot 9
python demo/flowce/validate_os_equation_mirror.py $run --slot 9
python demo/flowce/validate_os_equation_mirror.py $run --replace-with-cos
```

The mirror validator copies the source flash, boots without a saved RAM
state, requires guest USB `NF` for the selected OS Y variable, reinstalls the
archived FlowEVO image, and uses the original File menu to import and evaluate
the recovered equation. It retains
disposable flash and states under `.build/flowce/os-equation-mirror-*`.

## Limits

This recovers a **FlowEVO private copy** after reinstall; it does not restore
Y1 in the OS Y= menu automatically. A later OS Y1 replacement through guest
USB left the private copy stale across a RAM-clearing boot. A native Y= edit
could do the same, but that exact sequence has not been checked. Mirror failure
is counted in the native image but does not undo an already successful OS
write. The trial is off by default, and its Archive write path has not run on
physical hardware. The full image still has a separate first-key RAM reset
there.
