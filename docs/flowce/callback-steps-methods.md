---
title: Chain, product and substitution steps
sidebar_position: 67
---

# More FlowCE step methods in FlowEVO

The standard FlowEVO callback image now reaches five more original
step-by-step paths through the calculator's editor and Calculus menu on
Evo OS **7.1.0.4421** in the emulator. It is the same image as the
[hardware callback kit](hardware-callback-full-image-trial.md), SHA-256
`272eb5060059edda25899480fb3a4f2212e62613550d97fbba9fa64a5728eca6`.

| Input through the original menu | Result | First step method | Native viewer sections |
| --- | --- | --- | ---: |
| `diff(sin(x),x)` | `cos(x)` | Known derivative | 2 |
| `diff(sin(x²),x)` | `2*x*cos(x²)` | Chain rule | 4 |
| `diff(x*sin(x),x)` | `x*cos(x)+sin(x)` | Product rule | 4 |
| `integrate(sin(x),x)` | `-cos(x)` | Known integral | 2 |
| `integrate(2*x*cos(x²),x)` | `sin(x²)` | Constant multiple, followed by substitution | 5 |

The [pinned host step record](../../demo/flowce/evidence/flowevo-host-steps-methods.txt)
was made with v2.4 `hostgiac-phase0 -S`. It reports the same exact answers
and the named methods. The host's internal step count is not the native
viewer's section count: the viewer groups some steps and adds an answer
section.

The [callback replay](../../demo/flowce/validate_callback_steps_methods.py)
checks the native result, reads the viewer's section count from guest RAM,
visits every section with Right, and checks all section screenshots differ.
The first-method screenshots and the substitution section are pinned to
reviewed hashes. Enter returns to the original answer; normal Quit saves a
session, releases the OS allocation, restores SmartPad and leaves the XIP
image intact. All five cases reported zero guest resets and no new
unresolved platform-service calls. The [full result record](../../demo/flowce/evidence/flowevo-callback-steps-methods.json)
contains the answer and every section hash.

![Chain rule](evidence/flowevo-callback-steps-chain_derivative-rule.png)

![Product rule](evidence/flowevo-callback-steps-product_derivative-rule.png)

![Known integral](evidence/flowevo-callback-steps-sin_integral-rule.png)

![Substitution](evidence/flowevo-callback-steps-substitution_integral-section-2.png)

## Reproduce

Build and validate the [standard callback image](hardware-callback-full-image-trial.md#reproduce),
then run from the repository root:

```powershell
$run = '.build/flowce/giac-guest-<printed-run-id>'
python demo/flowce/validate_callback_steps_methods.py $run
python demo/flowce/package_callback_trial.py $run
```

To repeat the host comparison, build `hostgiac-phase0` as described in
[Phase 0](phase-0.md), then run:

```bash
hostgiac-phase0 -S \
  -e 'diff(sin(x),x)' -e 'diff(sin(x^2),x)' \
  -e 'diff(x*sin(x),x)' -e 'integrate(sin(x),x)' \
  -e 'integrate(2*x*cos(x^2),x)'
```

Other step methods, alternative methods, unsupported-method feedback,
long calculations, CE screen equivalence, and execution of the full image
on physical Evo hardware remain unverified. Earlier direct-mode full images
cleared RAM on the physical first key; this callback emulator replay does
not resolve that failure.
