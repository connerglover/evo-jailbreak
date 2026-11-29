---
title: Native Evo OS equation import trial
sidebar_position: 52
---

# Native Evo OS equation import trial

This emulator trial takes an equation through the Evo OS variable service and
FlowEVO's original **File → Import expression Y0–Y9** menu. It calls the
firmware's Y-equation lookup from native ARM code, translates the observed
Evo tokens to FlowCE tokens, and runs the result through Giac. It does not
replace the earlier private `EQY*` Archive path; that remains a fallback.

## Result

On OS 7.1.0.4421 in the emulator, Y1 was created in the native Evo editor
and exported as a type-7 resource by the [format probe](xip-os-equation-format-probe.md).
The validator sent that exact resource back to a running guest through USB
with `memtarget=0`, then opened FlowEVO through its installed SmartPad hook.
The original File menu imported Y1. The native `evo_os_equation_read_hits`
counter was **1**, unsupported token count was **0**, and the editor held
`x^2+1=>y1`. Pressing Enter produced `x^2+1` in FlowEVO's history. The
[checked report](../../demo/flowce/evidence/flowevo-os-equation-import.json)
records zero guest resets and the screenshot hashes.

![FlowEVO editor after importing Evo OS Y1](evidence/os-equation-imported.png)

![Giac result after evaluating the imported equation](evidence/os-equation-evaluated.png)

The native [reader](../../demo/flowce/phase3_main_os_equation.c) maps
**Y1–Y9** to the observed OS name-token range and calls the
OS 7.1.0.4421 wrapper at `0x004578e0`. It checks that the returned handle,
object, requested Y name, word count, and token data lie within the observed RAM
layout. The current bridge accepts X, decimal digits, basic arithmetic,
parentheses, comma, the decimal point, and the observed `sin`, `cos`, `tan`,
`ln`, `sqrt`, a leading negative sign, and the observed base-10 `log` template. The
[function-token probe](xip-os-equation-function-tokens.md)
records their native bytes. An unrecognized token causes the
reader to decline the equation and increment a diagnostic counter. This
limited vocabulary is an explicit gap from FlowCE's full CE token set.

## Reproduce

Build the trial image from the repository root with the pinned FlowCE source,
OS bundle, ARM toolchain, Python dependencies, and sibling emulator checkout:

```powershell
$env:EVO_MAIN_PIC_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_DATA_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_WORK_TRIAL='1'
$env:EVO_MAIN_XIP_RELOC_TRIAL='1'
$env:EVO_MAIN_XIP_SCAN_TRIAL='1'
$env:EVO_MAIN_ON_TRIAL='1'
$env:EVO_MAIN_HEAP_BYTES_TRIAL='200000'
$env:EVO_MAIN_RAM_FILE_TRIAL='1'
$env:EVO_MAIN_ARCHIVE_FILE_TRIAL='1'
$env:EVO_MAIN_RTC_SET_TRIAL='1'
$env:EVO_MAIN_OS_MATRIX_TRIAL='1'
$env:EVO_MAIN_OS_EQUATION_TRIAL='1'
python demo/flowce/probe_phase3_guest.py --main-direct
```

Use the printed `evidence_dir` as `$run`:

```powershell
$run='.build/flowce/giac-guest-<printed-run-id>'
python demo/flowce/validate_os_equation_import.py $run
foreach ($case in @('sin','cos','tan','ln','sqrt','negative-sqrt','fraction','log','y2','y9')) {
  python demo/flowce/validate_os_equation_import.py $run --case $case
}
python demo/flowce/validate_os_equation_import.py $run `
  --case sin --replace-from polynomial
```

The validator copies the image's pre-launch flash, transfers the retained
Y1 resource into guest RAM, opens SmartPad, dismisses the splash, navigates
the original File menu, imports Y1, evaluates it, and checks the native
counter, editor text, history and zero resets. The transfer uses the guest
USB service; an attempted Archive target (`memtarget=1`) returned `PM` for
this equation resource, while RAM target (`memtarget=0`) succeeded. The
resource's persistence across a fresh OS boot has not been established.
The eight expression cases also passed through the original File menu and Giac,
each with one native read, zero unsupported tokens, and zero guest resets;
their [reports](../../demo/flowce/evidence/flowevo-os-equation-import-sin.json)
are stored alongside the polynomial case.
The [log report](../../demo/flowce/evidence/flowevo-os-equation-import-log.json)
records the imported `log10((x))` and Giac's `ln(x)/ln(10)` result.
The [Y2](../../demo/flowce/evidence/flowevo-os-equation-import-y2.json)
and [Y9](../../demo/flowce/evidence/flowevo-os-equation-import-y9.json)
reports verify the two ends of the remaining Y range. Y3–Y8 use the same
name-token calculation in code but have not been replayed individually; Evo
OS Y0 has not been identified and still uses the private Archive fallback.
The [replacement replay](../../demo/flowce/evidence/flowevo-os-equation-import-replace-polynomial-to-sin.json)
sent `X²+1` to OS Y1, confirmed the firmware lookup returned that original
record, then sent `sin(X)` to the same OS name. The original FlowEVO File
menu imported and evaluated `sin(x)`, with one native read and zero resets.
That establishes lookup of the latest value in this guest sequence. Deletion,
Archive movement and physical replacement remain untested.

This is an **emulator-only** full-image trial. The owner's calculator still
clears RAM on the first key after the full FlowEVO splash. The native OS
lookup, token bridge, and File menu path have not run on physical hardware;
the trial image is not a hardware release.

The separate [native OS equation export trial](xip-os-equation-export-trial.md)
checks the reverse path from FlowEVO's original `=>y1` action into Evo Y= and
Graph. It uses the same guarded OS 7.1.0.4421 trial image.
The [callback import replay](callback-os-equation-import.md) checks five
equations through the full SmartPad callback image, including a native
instruction trace and normal Quit, in the emulator.
