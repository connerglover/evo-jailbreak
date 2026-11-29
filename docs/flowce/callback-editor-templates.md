---
title: Multi-field math templates in the callback
sidebar_position: 66
---

# Multi-field math templates in FlowEVO

The standard FlowEVO image runs the original FlowCE math-template menu through
SmartPad keypad events on Evo OS **7.1.0.4421** in the emulator. This replay
extends the earlier [root, power and fraction trial](xip-editor-template-trial.md)
to five templates that require moving between distinct input boxes. It uses
the standard callback image SHA-256
`272eb5060059edda25899480fb3a4f2212e62613550d97fbba9fa64a5728eca6`.

| Template | Calculator input after filling fields | Native result | Pinned FlowCE host answer |
| --- | --- | --- | --- |
| Definite integral | `integrate(x,x,0,1)` | `1/2` | `1/2  ~ 0.5` |
| Sum | `sum(x,k,1,3)` | `3*x` | `3*x` |
| Limit | `limit(x,x,0)` | `0` | `0` |
| Log with base | `logb(8,2)` | `3` | `3` |
| n-th root | `surd(8,3)` | `2` | `2` |

The [callback validator](../../demo/flowce/validate_callback_editor_templates.py)
opens the original Math menu for each case, checks the native edit-line
template before filling it, sends directional keys into the fields, and
checks the two native history rows after Enter. It compares screenshot hashes,
checks that no unresolved platform-service call was added, and verifies
normal Quit, saved session, allocation release, original SmartPad slot,
unchanged Archive image, and zero guest resets for every case. The
[result record](../../demo/flowce/evidence/flowevo-callback-editor-templates.json)
contains the five exact inputs, outputs and hashes.

![Definite integral template](evidence/flowevo-callback-editor-definite_integral-template.png)

![Definite integral result](evidence/flowevo-callback-editor-definite_integral-result.png)

![Sum template](evidence/flowevo-callback-editor-sum-template.png)

![n-th root result](evidence/flowevo-callback-editor-nth_root-result.png)

## Reproduce

Build and validate the [standard callback image](hardware-callback-full-image-trial.md#reproduce)
and use its printed run directory:

```powershell
$run = '.build/flowce/giac-guest-<printed-run-id>'
python demo/flowce/validate_callback_editor_templates.py $run
python demo/flowce/package_callback_trial.py $run
```

Build the pinned host driver using the [Phase 0 guide](phase-0.md), then
check its standard FlowCE answers with:

```bash
hostgiac-phase0 -k -p \
  -e 'integrate(x,x,0,1)' -e 'sum(x,k,1,3)' \
  -e 'limit(x,x,0)' -e 'logb(8,2)' -e 'surd(8,3)'
```

The `-k` path calls FlowCE's answer formatter; raw Giac `-p` alone can
print a different but equivalent form (for example `surd(8,3)` as
`8^(1/3)`).

## Evidence boundary

The standard image is built with `FLOWCE_STEPS`, not `FLOWCE_KHICAS`.
The subexpression-selection editor in `console.cc` is behind the latter
build flag and is outside this standard-release parity claim. Other Math
menu templates, cursor edge cases, CE screen equivalence, and execution of
this full image on physical Evo hardware remain open. The owner's earlier
direct-mode full-image trial reached the splash but cleared RAM on the
first key; this emulator callback replay does not resolve that hardware
failure.
