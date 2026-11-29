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
python demo/flowce/validate_callback_probability_parameters.py $run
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
The edited-input replay changes Normal and Binomial parameters through the
original on-screen fields, cycles the region and inverse actions, checks
invalid-input recovery, and compares each result with SciPy.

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

## Edited fields and region modes

The [edited-input result](../../demo/flowce/evidence/flowevo-callback-probability-parameters.json)
uses the standard callback image SHA-256
`272eb5060059edda25899480fb3a4f2212e62613550d97fbba9fa64a5728eca6`.
The Normal case sets mean 2, standard deviation 3, lower 1 and upper 4.
The Binomial case sets n=12, p=0.3, lower 3 and upper 7.

| Original UI mode | Displayed result | Independent SciPy value |
| --- | --- | --- |
| Normal interval | `P(1<=X<=4)=0.3781` | 0.378066… |
| Normal left / right | `0.7475` / `0.6306` | 0.747507… / 0.630558… |
| Inverse Normal left / right | `x=6.935` / `x=-2.935` | 6.934560… / −2.934560… |
| Inverse Normal middle | `-3.88<=X<=7.88` | −3.879891… to 7.879891… |
| Binomial interval | `P(3<=X<=7)=0.7377` | 0.737695… |
| Binomial left / right / exactly 3 | `0.9905` / `0.7472` / `0.2397` | 0.990510… / 0.747184… / 0.239700… |

Entering standard deviation 0 displayed **More than 0** while retaining
the previous result. Deleting that input and entering 2 recovered a result
of `0.3829`, matching the independent 0.382924… value. No unresolved
platform-service counter changed. Both replay branches saved a session,
released the OS allocation, restored SmartPad and recorded zero guest resets.

![Invalid standard deviation](evidence/flowevo-callback-probability-normal_invalid_sigma.png)

![Inverse Normal middle area](evidence/flowevo-callback-probability-normal_inverse_middle.png)

![Binomial exact probability](evidence/flowevo-callback-probability-binomial_equal.png)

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

The edited replay covers one nondefault parameter set for Normal and
Binomial. Other distributions' parameter sets, interval/test alternatives,
invalid-input cases, CE visual parity, and physical execution remain
unverified. This repair does not explain the
first-key RAM clear seen with earlier direct-mode full images on the
owner's calculator.
