---
title: Native Evo function equation output
sidebar_position: 54
---

# Native Evo function equation output

This trial checks the reverse direction of the [function token
probe](xip-os-equation-function-tokens.md): FlowEVO evaluates nine expressions
through its original editor and writes their Y1 results into Evo OS equation
storage. The build is the OS 7.1.0.4421 XIP trial from the
[equation export guide](xip-os-equation-export-trial.md).

## Emulator result

Each run began with guest USB reporting `NF` for Y1. For the original eight
cases, guest USB returned the same type-7 resource hash as a separate
equation entered in Evo's native Y= editor. The ninth, `log10(X)`, is
canonicalized by pinned Giac to `ln(X)/ln(10)` before the OS write; it is
mathematically equal but has different token bytes from the native Y= log
template. The native Y= and Graph screens displayed each function. Every case
recorded one native writer hit, no writer failure, and zero guest resets.

| Original FlowEVO entry | Native Y1 tokens | OS Graph colored pixels | Evidence |
| --- | --- | ---: | --- |
| `sin(X)=>y1` | `e43f e817 e411 0000` | 741 | [Report](../../demo/flowce/evidence/flowevo-os-equation-export-sin.json) |
| `asin(X)=>y1` | `e440 e817 e411 0000` | 67 | [Report](../../demo/flowce/evidence/flowevo-os-equation-export-asin.json) |
| `cos(X)=>y1` | `e441 e817 e411 0000` | 738 | [Report](../../demo/flowce/evidence/flowevo-os-equation-export-cos.json) |
| `acos(X)=>y1` | `e442 e817 e411 0000` | 84 | [Report](../../demo/flowce/evidence/flowevo-os-equation-export-acos.json) |
| `tan(X)=>y1` | `e443 e817 e411 0000` | 4110 | [Report](../../demo/flowce/evidence/flowevo-os-equation-export-tan.json) |
| `atan(X)=>y1` | `e444 e817 e411 0000` | 638 | [Report](../../demo/flowce/evidence/flowevo-os-equation-export-atan.json) |
| `ln(X)=>y1` | `e43b e817 e411 0000` | 346 | [Report](../../demo/flowce/evidence/flowevo-os-equation-export-ln.json) |
| `exp(X)=>y1` | `e43c e410 e817 e411 e411 0000` | 501 | [Report](../../demo/flowce/evidence/flowevo-os-equation-export-exp.json) |
| `log10(X)=>y1` | `e43b e817 e411 e42b e43b e402 e401 e411 0000` | 324 | [Report](../../demo/flowce/evidence/flowevo-os-equation-export-log.json) |

The pinned host build also returns `ln(x)/ln(10)` for `log10(x)=>y1`. The
guest OS Y= screen showed that form and OS Graph drew the positive-domain
curve with zero resets. This checks a semantic export, not an exact native
log-template round trip.

The graph counts are a coarse check. The retained screenshots show the actual
curves, including tangent's repeated asymptotes, logarithm's positive-X
domain, and the inverse sine and cosine domains of -1 to 1.

![Evo Y= editor showing FlowEVO's sin(X)](evidence/os-equation-export-sin-yequ.png)

![Evo Graph showing FlowEVO's sin(X)](evidence/os-equation-export-sin-graph.png)

![Evo Graph showing FlowEVO's cos(X)](evidence/os-equation-export-cos-graph.png)

![Evo Graph showing FlowEVO's tan(X)](evidence/os-equation-export-tan-graph.png)

![Evo Graph showing FlowEVO's ln(X)](evidence/os-equation-export-ln-graph.png)

![Evo Graph showing FlowEVO's asin(X)](evidence/os-equation-export-asin-graph.png)

![Evo Graph showing FlowEVO's acos(X)](evidence/os-equation-export-acos-graph.png)

![Evo Graph showing FlowEVO's atan(X)](evidence/os-equation-export-atan-graph.png)

![Evo Graph showing FlowEVO's exp(X)](evidence/os-equation-export-exp-graph.png)

![Evo Y= editor showing canonical log10(X)](evidence/os-equation-export-log-yequ.png)

![Evo Graph showing canonical log10(X)](evidence/os-equation-export-log-graph.png)

## Reproduce

Build the diagnostic image with the flags in the
[equation export guide](xip-os-equation-export-trial.md#reproduce), then set
`$run` to its printed `evidence_dir`:

```powershell
$run='.build/flowce/giac-guest-<printed-run-id>'
python demo/flowce/probe_os_equation_functions.py
foreach ($case in @('sin','asin','cos','acos','tan','atan','ln','exp','log')) {
  python demo/flowce/validate_os_equation_export.py $run --case $case
}
foreach ($case in @('asin','acos','atan','exp')) {
  python demo/flowce/validate_os_equation_import.py $run --case $case
}
wsl -d Ubuntu -- bash -lc 'ASAN_OPTIONS=detect_leaks=0 /home/conner/flowce-phase0-host/bin/hostgiac-phase0 -p -k -e "log10(x)=>y1"'
```

The probe creates native Y1 records through the guest OS editor and guest
USB. The validator copies prelaunch guest flash, evaluates each expression in
FlowEVO, quits, exports OS Y1 through guest USB, and opens Y= and Graph. It
checks the exact token bytes and saves screenshots and native counters.

## Boundary

This is emulator evidence for one firmware build. It does not verify the
physical calculator's equation layout or make the full FlowEVO image safe to
run there. The owner reported that the full image clears RAM after its first
splash key; these function-output paths have not crossed that checkpoint on
hardware. Nested exponential templates remain guarded because the Evo editor
produced a different closing pattern for `e^(sin(X))`. Other functions,
graph settings, Archive persistence, and full CE file compatibility remain open.
