---
title: Callback OS equation import
sidebar_position: 53
---

# Evo OS Y= to FlowEVO callback

This trial imports an Evo OS equation through FlowEVO's original **File →
Import expression Y0–Y9** menu in the full SmartPad callback image. The
direct keypad version is described in the [native OS import trial](xip-os-equation-import-trial.md).
The bridge is specific to OS **7.1.0.4421** and its observed token and
object layout.

## Reproduce in the emulator

From the repository root in PowerShell, with the dependencies and supplied
firmware described in the [owned callback trial](owned-callback-fiber-trial.md):

```powershell
$env:EVO_MAIN_PIC_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_DATA_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_WORK_TRIAL='1'
$env:EVO_MAIN_XIP_RELOC_TRIAL='1'
$env:EVO_MAIN_XIP_SCAN_TRIAL='1'
$env:EVO_MAIN_HEAP_BYTES_TRIAL='200000'
$env:EVO_MAIN_RAM_FILE_TRIAL='1'
$env:EVO_MAIN_ARCHIVE_FILE_TRIAL='1'
$env:EVO_MAIN_OS_EQUATION_TRIAL='1'
python demo/flowce/probe_phase3_guest.py --main-fiber
$run='.build/flowce/giac-guest-<printed-run-id>'
python demo/flowce/validate_callback_owned_fiber.py $run
foreach ($case in @('polynomial','sin','log','exp','y9')) {
  python demo/flowce/validate_callback_os_equation_import.py `
    $run --case $case
}
```

The builder prints `evidence_dir`. Each validator run copies its own flash,
sends a retained type-7 equation resource to OS RAM through guest USB, opens
SmartPad, dismisses the FlowEVO splash, selects the original File import
item, chooses the Y slot, and presses Enter to evaluate. The source equation
resources were originally exported from the guest Evo OS Y= editor; see the
[format probe](xip-os-equation-format-probe.md). The validator checks the
native reader counter, the exact editor text and Giac history, a guest CPU
instruction trace in the native reader, normal Quit, SmartPad restoration,
unchanged XIP image, and zero guest resets. Full logs and states remain in
the printed `.build/flowce` directory.

## Observed result

| Source OS slot | FlowEVO editor after import | Giac history result |
| --- | --- | --- |
| Y1=`X²+1` | `x^2+1=>y1` | `x^2+1` |
| Y1=`sin(X)` | `sin(x)=>y1` | `sin(x)` |
| Y1=`log(X)` | `log10((x))=>y1` | `ln(x)/ln(10)` |
| Y1=`exp(X)` | `exp(x)=>y1` | `exp(x)` |
| Y9=`9` | `9=>y9` | `9` |

Each [case record](../../demo/flowce/evidence/flowevo-callback-os-equation-import-polynomial.json)
reports one OS reader hit, zero unsupported tokens, normal Quit, and zero
guest resets. The [polynomial native trace](../../demo/flowce/evidence/flowevo-callback-os-equation-import-native-trace.log)
shows a Thumb `push.w` fetched at relocated address `0x00f984e8`; that address
belongs to this built image, not a fixed firmware entry. The
[imported editor](evidence/flowevo-callback-os-y1-imported.png) and
[evaluated result](evidence/flowevo-callback-os-y1-evaluated.png) are captured
from the guest screen. The [callback export replay](callback-os-equation-export.md)
checks the reverse `1=>y1` path into OS Y= and Graph.

These are emulator results. The full callback image has not passed its
first-key test on the owner's physical calculator, and the OS lookup/token
bridge has not run there. The five checked equations do not imply full CE
token coverage or durable Y= storage after a loading-screen boot.
