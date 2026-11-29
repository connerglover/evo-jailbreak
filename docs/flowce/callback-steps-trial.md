---
title: Step-by-step viewer in the callback build
sidebar_position: 34
---

# Step-by-step viewer in the callback build

The full FlowEVO callback image reaches the original FlowCE step viewer
through the Evo guest keypad on OS 7.1.0.4421. This is emulator evidence for
the steps-enabled standard v2.4 port, not a Plus CE screen comparison or a
physical full-image test.

## Reproduce

Build the [owned callback image](owned-callback-fiber-trial.md) and run its
base validator. Then run:

```powershell
python demo/flowce/validate_callback_steps.py <evidence_dir>
python demo/flowce/package_callback_trial.py <evidence_dir>
```

Each case starts from a separate copy of the installed callback splash
state and matching guest flash. The replay enters `x²`, opens the calculus
menu **while still editing**, and selects Derivative or Integral. Enter
evaluates the expression; another Enter opens the steps. Right reaches the
final answer and Enter returns to the calculation. The direct-image replay
used a different answer/menu ordering, so its key sequence is not reused
unchanged here.

The validator reads native history, traces original `focus_steps()` Thumb
instructions at `0x00e4c328`, checks two committed step-screen hashes,
checks the active callback slot after returning, and checks Archive save,
OS allocation release, and usual SmartPad restoration after Quit.

## Results

| Case | Console answer | Step viewer |
| --- | --- | --- |
| `d/dx x²` | `2*x` | Power rule, then `2x` answer panel |
| `∫x² dx` | `x^3/3` | Power rule, then `x³/3 + C` answer panel |

![Derivative Power rule in the callback build](evidence/flowevo-callback-derivative-rule.png)

![Integral final answer in the callback build](evidence/flowevo-callback-integral-final.png)

Both cases returned to their calculation, retained the exact answer in a
CRC-valid Archive session after normal Quit, restored the original SmartPad
slot, released the OS allocation, and reported zero guest resets. The
[compact report](../../demo/flowce/evidence/flowevo-callback-steps.json)
includes all four screen hashes per case. The
[derivative](../../demo/flowce/evidence/flowevo-callback-steps-derivative-native-trace.log)
and [integral](../../demo/flowce/evidence/flowevo-callback-steps-integral-native-trace.log)
traces show the native step viewer entry.

## Limits

This particular replay covers one Power-rule derivative and one Power-rule
integral. The [expanded method replay](callback-steps-methods.md) checks five
more expressions, including chain rule, product rule, and substitution, through
the same callback image. Alternatives, cancellation, memory pressure, CE
visual parity, and the full callback image's physical first-key behavior remain
unverified. Earlier direct-mode full images cleared RAM after a physical
first key; this callback replay does not override that observation.
