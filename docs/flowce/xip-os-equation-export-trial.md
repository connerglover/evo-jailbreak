---
title: Native Evo OS equation export trial
sidebar_position: 53
---

# Native Evo OS equation export trial

This emulator trial connects FlowEVO's original `expression=>yN` evaluation
path to Evo OS Y equations. It complements the [OS equation import
trial](xip-os-equation-import-trial.md). The code is specific to OS
**7.1.0.4421** and is enabled only by `EVO_MAIN_OS_EQUATION_TRIAL=1`.

## What was observed

The Evo Y= editor stores its equation in a RAM object reachable through the
firmware lookup at `0x004578e0`. A lookup for the 16-bit Y1 name token
`0xe840` and internal type `9` returns a handle to that object. The editor's
commit path calls `0x00452f48` to resize the token vector. During native Y=
entry, guest write watchpoints recorded the object's activation flag changing
first to `2` at `0x004e01e8`, then to `6` at `0x00456b00`. These are observed
firmware instructions and layout for this build, not a documented SDK ABI.

The Y handle table has a material per-slot difference. A direct
[lookup probe](../../src/bin/probe_os_equation_handle.rs) in a guest Home
state found Y1's token-vector handle one 32-bit entry before its object
handle, while Y2 and Y9 put it two entries before. The writer therefore
checks nearby handle entries for a unique pointer to the looked-up object's
vector at `object+0x24`; it does not assume the Y1 offset for every slot.

The write watchpoints can be repeated after the
[format probe](xip-os-equation-format-probe.md) prints its `.build/flowce/os-equation-*`
directory. For that provisioned OS 7.1.0.4421 guest, the probe found the Y1
object at `0x200f412c`, so its flag word starts at `0x200f4130`:

```powershell
python demo/flowce/probe_os_equation.py
$probe='.build/flowce/os-equation-<printed-run-id>'
cargo build --release --bin trace_guest_break
target/release/trace_guest_break.exe "$probe/equation.flash" `
  "$probe/yequ.state" watch:200f4130 xton "$probe/flag-1.state" 300000000
target/release/trace_guest_break.exe "$probe/equation.flash" `
  "$probe/flag-1.state" watch:200f4130 none "$probe/flag-2.state" 300000000
```

The first stop printed `Write, value: 2, pc: 5112296` (`0x004e01e8`);
the second printed `Write, value: 6, pc: 4549376` (`0x00456b00`). The object
address is an observed allocation, so derive the flag address again if a
different emulator state allocates Y1 elsewhere.

The guarded [writer](../../demo/flowce/phase3_main_os_equation.c) checks the
name, token length, handle, object address, and Y name. It translates a small
observed FlowCE token set, asks the firmware to resize the vector, redoes the
lookup in case allocation moved the object, copies the native tokens, and
sets the two observed activation bits. The single CE square token expands to
Evo exponent and digit `2`. The previous private `EQY*` Archive writer remains
available when the OS lookup has no usable Y object.

The [function output trial](xip-os-equation-function-output.md) separately
checked `sin(X)`, `cos(X)`, `tan(X)`, and `ln(X)` from the original FlowEVO
editor into OS Y1, then through OS USB, Y=, and Graph.
The [callback export replay](callback-os-equation-export.md) separately
checks `1=>y1` through the full SmartPad callback image, normal Quit, OS USB,
Y=, and Graph in the emulator.

## Checked guest results

| Case | Before FlowEVO | Original FlowEVO action | OS USB readback after Quit | OS Graph |
| --- | --- | --- | --- | --- |
| New Y1 | USB `NF` | `1=>y1` | `02e4 0000`, flags 6 | Horizontal blue line |
| New Y2 | USB `NF` | `2=>y2` | `03e4 0000`, flags 6 | Horizontal line |
| New Y3 | USB `NF` | `3=>y3` | `04e4 0000`, flags 6 | Horizontal black line |
| New Y4–Y8 | USB `NF` for each | `N=>yN` | Native digit `N` plus terminator, flags 6 | Horizontal line at each expected row |
| New Y9 | USB `NF` | `9=>y9` | `0ae4 0000`, flags 6 | Horizontal line |
| Square root | USB `NF` for Y1 | `sqrt(2)=>y1` | `39e4 03e4 11e4 0000`, flags 6 | Blue line near y=1.414 |
| Negative square root | USB `NF` for Y1 | `-sqrt(2)=>y1` | `2ee4 39e4 03e4 11e4 0000`, flags 6 | Blue line near y=-1.414 |
| Fraction | USB `NF` for Y1 | `1/2=>y1` | `02e4 2be4 03e4 0000`, flags 6 | Blue line at y=0.5 |
| Pi | USB `NF` for Y1 | `pi=>y1` | `0de4 0000`, flags 6 | Blue line near y=3.14 |
| Exponential | USB `NF` for Y1 | `exp(X)=>y1` | `3ce4 10e4 17e8 11e4 11e4 0000`, flags 6 | Rising blue curve |
| Shrink | Y1=`X²+1` | `1=>y1` | `02e4 0000`, flags 6 | Horizontal blue line |
| Expand | Y1=`sin(X)` | `X²+1=>y1` | `17e8 2ce4 03e4 28e4 02e4 0000`, flags 6 | Blue parabola |

All nine fresh-slot cases and the Y1 square-root, negative square-root,
fraction, pi, exponential, shrink, and expand cases had one native writer hit, zero writer
failures, and zero guest resets. The Evo Y= editor showed the resulting Y
variable. The [new Y1](../../demo/flowce/evidence/flowevo-os-equation-export-new.json),
[new Y2](../../demo/flowce/evidence/flowevo-os-equation-export-new-y2.json),
[new Y3](../../demo/flowce/evidence/flowevo-os-equation-export-new-y3.json),
[new Y4](../../demo/flowce/evidence/flowevo-os-equation-export-new-y4.json),
[new Y5](../../demo/flowce/evidence/flowevo-os-equation-export-new-y5.json),
[new Y6](../../demo/flowce/evidence/flowevo-os-equation-export-new-y6.json),
[new Y7](../../demo/flowce/evidence/flowevo-os-equation-export-new-y7.json),
[new Y8](../../demo/flowce/evidence/flowevo-os-equation-export-new-y8.json),
[new Y9](../../demo/flowce/evidence/flowevo-os-equation-export-new-y9.json),
[square root](../../demo/flowce/evidence/flowevo-os-equation-export-sqrt.json),
[negative square root](../../demo/flowce/evidence/flowevo-os-equation-export-negative-sqrt.json),
[fraction](../../demo/flowce/evidence/flowevo-os-equation-export-fraction.json),
[pi](../../demo/flowce/evidence/flowevo-os-equation-export-pi.json),
[exponential](../../demo/flowce/evidence/flowevo-os-equation-export-exp.json),
[shrink](../../demo/flowce/evidence/flowevo-os-equation-export.json), and
[expand](../../demo/flowce/evidence/flowevo-os-equation-export-expand.json)
reports retain exact USB bytes and screenshot hashes. The constant graph check
counts nonwhite pixels on the expected horizontal row, 319 for every slot;
Y3 uses a black line, so a color-only check would miss it. Both square-root
and fraction lines had 319 nonwhite pixels at their expected rows. The Y1
parabola check counted 399 colored pixels. The original File menu import also passed
in this rebuilt image with one native read and zero resets.

A separate [unsupported-token check](../../demo/flowce/evidence/flowevo-os-equation-export-unsupported.json)
evaluated `i=>y1` with an existing OS Y1. The writer recorded one
failure and no successful write; guest USB still returned the original
`X²+1`, no conflicting private `EQY1` appeared, and the guest did not reset.

![Evo Y= editor showing a Y1 created by FlowEVO](evidence/os-equation-export-new-yequ.png)

![Evo graphing FlowEVO's Y1=1](evidence/os-equation-export-new-graph.png)

![Evo Y= editor showing FlowEVO's Y2=2](evidence/os-equation-export-new-y2-yequ.png)

![Evo Y= editor showing FlowEVO's Y3=3](evidence/os-equation-export-new-y3-yequ.png)

![Evo graphing FlowEVO's black Y3=3 line](evidence/os-equation-export-new-y3-graph.png)

![Evo Y= editor showing FlowEVO's Y9=9](evidence/os-equation-export-new-y9-yequ.png)

![Evo graphing FlowEVO's Y9=9](evidence/os-equation-export-new-y9-graph.png)

![Evo Y= editor showing FlowEVO's Y1=sqrt(2)](evidence/os-equation-export-sqrt-yequ.png)

![Evo graphing FlowEVO's Y1=sqrt(2)](evidence/os-equation-export-sqrt-graph.png)

![Evo Y= editor showing FlowEVO's Y1=-sqrt(2)](evidence/os-equation-export-negative-sqrt-yequ.png)

![Evo graphing FlowEVO's Y1=-sqrt(2)](evidence/os-equation-export-negative-sqrt-graph.png)

![Evo Y= editor showing FlowEVO's Y1=1/2](evidence/os-equation-export-fraction-yequ.png)

![Evo graphing FlowEVO's Y1=1/2](evidence/os-equation-export-fraction-graph.png)

![Evo Y= editor showing FlowEVO's Y1=pi](evidence/os-equation-export-pi-yequ.png)

![Evo graphing FlowEVO's Y1=pi](evidence/os-equation-export-pi-graph.png)

The fresh-slot result is narrower than a general variable creation API. USB
reported `NF` before FlowEVO, but the firmware lookup found a same-name OS
object with an empty token vector. Populating that object made Y1–Y9 visible
to USB, Y=, and Graph. This trial has not shown how to allocate a wholly absent
Y object or move an equation to Archive. The reader treats an empty OS slot
as missing so a private `EQY*` record can still be imported.

## Reproduce

Use the pinned FlowCE source, supplied OS bundle, sibling `ti84evo-emu`
checkout, ARM toolchain, Rust/Cargo, Python, `cbor2`, and Pillow. From the
repository root:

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

Use the printed `evidence_dir`:

```powershell
$run='.build/flowce/giac-guest-<printed-run-id>'
foreach ($slot in 1..9) {
  python demo/flowce/validate_os_equation_export.py $run --case new --slot $slot
}
python demo/flowce/validate_os_equation_export.py $run --case shrink
python demo/flowce/validate_os_equation_export.py $run --case expand
python demo/flowce/validate_os_equation_export.py $run --case sqrt
python demo/flowce/validate_os_equation_export.py $run --case negative-sqrt
python demo/flowce/validate_os_equation_export.py $run --case fraction
python demo/flowce/validate_os_equation_export.py $run --case pi
python demo/flowce/validate_os_equation_export.py $run --case exp
python demo/flowce/validate_os_equation_export.py $run --case unsupported-nested-exp
python demo/flowce/validate_os_equation_export.py $run --case unsupported
python demo/flowce/validate_os_equation_import.py $run
cargo build --release --bin probe_os_equation_handle
foreach ($slot in @(1,2,9)) {
  target/release/probe_os_equation_handle.exe "$run/before-smartpad.flash" `
    "$run/home.state" $slot
}
```

The validator starts from the guest's prelaunch flash and saved state. For
the replacement cases it transfers a previously guest-exported type-7
equation over guest USB. It then opens SmartPad, runs FlowEVO's original
evaluation UI, quits normally, exports the selected Y variable through guest
USB, opens the Evo Y= editor, and checks the OS graph. USB reports `BZ` while the native SmartPad
callback is active, so the export occurs after Quit.

## Limits

This is **emulator-only** evidence. The owner's calculator runs OS
7.1.0.4421, but the full FlowEVO image still clears RAM after the first
splash key on physical hardware. None of these native OS equation calls or
flag writes has passed that hardware checkpoint. The writer recognizes only
the mapped token subset. Y1–Y9 were exercised for constant native output;
only Y1 was checked with square-root, negative square-root, fraction, pi,
polynomial, trigonometric, and logarithmic expressions. Y0, broader token
grammar, deletion, Archive movement, durable equation storage, interrupted
writes, and source-compatible CE file conversion remain open.
The [fresh-boot check](xip-os-equation-fresh-boot.md) has since found that
both FlowEVO-written and native-editor Y1 equations disappear after a new
emulator boot from their unchanged flash, with no explicit Archive move.
The private `EQY*` fallback is used only when no usable OS Y slot is found.
An unsupported token instead fails the OS write to avoid saving a private
record that shadows a stale OS equation. The pinned FlowCE evaluation path
currently ignores this failure result, so a visible error message is still
needed before a general hardware release.
