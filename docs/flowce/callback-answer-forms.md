---
title: Answer forms in the callback image
sidebar_position: 68
---

# Answer forms through the original result screen

The standard FlowEVO callback image on emulated Evo OS **7.1.0.4421** now
cycles six result types with the calculator's TRACE key, mapped to FlowCE F4.
The image is the [hardware callback kit](hardware-callback-full-image-trial.md),
SHA-256 `272eb5060059edda25899480fb3a4f2212e62613550d97fbba9fa64a5728eca6`.
Each case starts from a separate guest USB-installed image, enters the input
through the original editor, evaluates it, cycles every available alternative
and returns to the original result.

| Original result | F4 alternatives reached | Source method |
| --- | --- | --- |
| `1/2` | `0.5` | Decimal |
| `sqrt(2)` | `1.41421` | Decimal |
| `x²−1` | `(x−1)(x+1)` | Factored |
| `x²+4x+5` | `(x+2)²+1` | Completed square |
| `2sin(x)cos(x)` | `sin(2x)`, then `2tan(x)/(tan(x)²+1)` | Trig combined, then in terms of tan |
| `∫x dx = x²/2` | `x` | Derivative matches the integrand |

The [pinned host driver record](../../demo/flowce/evidence/flowevo-host-answer-forms.txt)
matches the first five alternative sequences using `hostgiac-phase0 -k -F -p`.
It prints only “back” for `integrate(x,x)`: that driver does not supply the
original console input to `answer_forms_input`. The full guest console does,
so its antiderivative check is an additional UI-path observation rather than
a claimed host comparison.

The [replay](../../demo/flowce/validate_callback_answer_forms.py) checks the
native console rows and reviewed screenshot hash after each F4 press, verifies
the input-return count, and confirms no new unresolved service calls. The
[trace](../../demo/flowce/evidence/flowevo-callback-form-native-trace.log)
records original `console_cycle_form()` Thumb instructions at `0x00e4cd14`.
Normal Quit saves the original expression and result, releases the OS
allocation, restores usual SmartPad, and leaves the archived native image
unchanged. All six cases reported zero guest resets. The [full result record](../../demo/flowce/evidence/flowevo-callback-answer-forms.json)
contains each exact answer and screenshot hash.

![Completed square alternative](evidence/flowevo-callback-form-completed_square-1.png)

![Trig form in terms of tan](evidence/flowevo-callback-form-trig-2.png)

![Antiderivative check](evidence/flowevo-callback-form-antiderivative_check-1.png)

## Reproduce

Build and validate the [standard callback image](hardware-callback-full-image-trial.md#rebuild-and-validate),
then from the repository root run:

```powershell
$run = '.build/flowce/giac-guest-<printed-run-id>'
python demo/flowce/validate_callback_answer_forms.py $run
python demo/flowce/package_callback_trial.py $run
```

For the pinned host comparison, build `hostgiac-phase0` as described in
[Phase 0](phase-0.md), then run:

```bash
hostgiac-phase0 -k -F -p \
  -e '1/2' -e 'sqrt(2)' -e 'x^2-1' -e 'x^2+4*x+5' \
  -e '2*sin(x)*cos(x)' -e 'integrate(x,x)'
```

Other algebraic and trigonometric forms, expensive expressions, cancellation,
CE screen comparison, and full-image execution on physical Evo hardware remain
unverified. Earlier direct-mode full images cleared RAM on the physical first
key; this emulator callback replay does not resolve that failure.
