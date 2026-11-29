---
title: Probability screens in the callback build
sidebar_position: 36
---

# Probability screens in the callback build

The full FlowEVO callback image runs all five original FlowCE distribution
screens and four interval/test cards through the TI-84 Evo OS 7.1.0.4421
guest keypad. This is an emulator result; the full callback image has not
run on physical hardware.

## Reproduce

Build and validate the [owned callback image](owned-callback-fiber-trial.md).
The expanded suite uses SciPy for independent numerical values (the checked
run used 1.18.1). Then run from the repository root:

```powershell
python -m pip install scipy==1.18.1
$run='.build/flowce/giac-guest-<printed-run-id>'
python demo/flowce/validate_callback_probability.py $run
python demo/flowce/validate_callback_probability_suite.py $run
```

The replay opens More → Probability after leaving the splash. It switches
to inverse normal with the third bottom action and chooses Binomial from
the distribution menu using **Alpha+Y=** for the first bottom action. The
validator checks all three screen hashes, compares the displayed values
with independent host calculations, checks that no additional unresolved
native service was called, and verifies normal Quit, Archive save, OS
allocation release, SmartPad restoration, intact XIP image, and zero guest
resets. The expanded suite selects each of the five distributions, opens all
four Tests cards, compares the native `pres` result in guest RAM against
SciPy to displayed precision, and quits from the nested t-test screen.

## Checked results

| Screen | Displayed result | Independent calculation |
| --- | --- | --- |
| Normal interval −1 to 1 | `0.6827` | `0.6826894921…` |
| Inverse normal, area 0.95 | `1.645` | `1.6448536269…` |
| Binomial n=10, p=0.5, 2 to 5 | `0.6123` | `0.6123046875` |
| t(df=10), −1 to 1 | `0.6591` | `0.6591068677…` |
| Chi-square(df=5), −1 to 1 | `0.03743` | `0.0374342268…` |
| Poisson(λ=3), 2 to 5 | `0.7169` | `0.7169337845…` |
| 1-proportion z interval, x=58, n=100, C=0.95 | `(0.4833,0.6767)` | `(0.4832643…,0.6767357…)` |
| 1-proportion z test, p₀=0.5, x=58, n=100 | `z=1.6, p=0.1096` | `p=0.1095986…` |
| 1-sample t interval, x̄=5, s=1.2, n=25, C=0.95 | `(4.505,5.495)` | `(4.5046643…,5.4953357…)` |
| 1-sample t test, μ₀=5, x̄=5.4, s=1.2, n=25 | `t=1.667, p=0.1086` | `p=0.1085801…` |

![Normal probability in the callback build](evidence/flowevo-callback-prob-normal.png)

![Inverse normal in the callback build](evidence/flowevo-callback-prob-inverse.png)

![Binomial probability in the callback build](evidence/flowevo-callback-prob-binomial.png)

![Chi-square probability](evidence/flowevo-callback-probability-chi.png)

![Poisson probability](evidence/flowevo-callback-probability-poisson.png)

![One-proportion z interval](evidence/flowevo-callback-probability-z_interval.png)

![One-sample t test](evidence/flowevo-callback-probability-t_test.png)

The [compact result](../../demo/flowce/evidence/flowevo-callback-probability.json)
records the exact host values, checked screen hashes, service counter, and
cleanup result.
The [expanded result](../../demo/flowce/evidence/flowevo-callback-probability-suite.json)
records all nine native result strings, the independent calculations, screen
hashes, zero resets, and normal Quit from inside a test.

## Tests-card reset and repair

The first replay of the Tests action reset the emulator. The pinned source
called `focus_bar_tabs(0, -1)` just before opening the card, although
`focus_bar_tabs` reads five entries from the pointer. The
[caller trace](../../demo/flowce/evidence/flowevo-callback-probability-tests-before-caller-trace.log)
shows `r0=0` passed to that call; the
[callee trace](../../demo/flowce/evidence/flowevo-callback-probability-tests-before-null-trace.log)
ends on `ldr.w r1, [r6, r4, lsl #2]` with `r6=0`, followed by a guest reset.
The [Evo build overlay](../../demo/flowce/probe_upstream_ui.py) now calls
`ptabs()` to draw the existing non-null probability labels. The pinned
release source remains unchanged. On the rebuilt image, all four cards
rendered, their results matched independent calculations, and Quit from the
t-test released the OS allocation and restored SmartPad. The original
normal, inverse-normal, and binomial screen hashes remained unchanged.

## Limits

These are default settings from the larger FlowCE statistics feature. Other
parameters, tail modes, inverse distributions, test alternatives, CE visual
parity, and physical execution remain unverified. This repair does not explain the
first-key RAM clear seen with earlier direct-mode full images on the
owner's calculator.
