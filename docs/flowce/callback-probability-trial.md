---
title: Probability screens in the callback build
sidebar_position: 36
---

# Probability screens in the callback build

The full FlowEVO callback image runs three original FlowCE probability
screens through the TI-84 Evo OS 7.1.0.4421 guest keypad. This is an
emulator result; the full callback image has not run on physical hardware.

## Reproduce

Build and validate the [owned callback image](owned-callback-fiber-trial.md).
Then run from the repository root:

```powershell
python demo/flowce/validate_callback_probability.py <evidence_dir>
python demo/flowce/package_callback_trial.py <evidence_dir>
```

The replay opens More → Probability after leaving the splash. It switches
to inverse normal with the third bottom action and chooses Binomial from
the distribution menu using **Alpha+Y=** for the first bottom action. The
validator checks all three screen hashes, compares the displayed values
with independent host calculations, checks that no additional unresolved
native service was called, and verifies normal Quit, Archive save, OS
allocation release, SmartPad restoration, intact XIP image, and zero guest
resets.

## Checked results

| Screen | Displayed result | Independent calculation |
| --- | --- | --- |
| Normal interval −1 to 1 | `0.6827` | `0.6826894921…` |
| Inverse normal, area 0.95 | `1.645` | `1.6448536269…` |
| Binomial n=10, p=0.5, 2 to 5 | `0.6123` | `0.6123046875` |

![Normal probability in the callback build](evidence/flowevo-callback-prob-normal.png)

![Inverse normal in the callback build](evidence/flowevo-callback-prob-inverse.png)

![Binomial probability in the callback build](evidence/flowevo-callback-prob-binomial.png)

The [compact result](../../demo/flowce/evidence/flowevo-callback-probability.json)
records the exact host values, checked screen hashes, service counter, and
cleanup result.

## Limits

These are three settings from the larger FlowCE statistics feature. Other
distributions, tests, input changes, CE visual parity, and physical
execution remain unverified. The callback result does not explain the
first-key RAM clear seen with earlier direct-mode full images on the
owner's calculator.
