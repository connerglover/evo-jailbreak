---
title: Area form and X key replay
sidebar_position: 59
---

# Area form and X key replay

The original FlowCE **F2 Calculus → Applications → Area** form now evaluates
`area(x,0,1)` from calculator key presses in the OS 7.1.0.4421 emulator.
The exact result is `1/2`; **Up, F4** displays `0.5`. Normal Quit releases
the OS allocation, and the usual SmartPad screen reopens. Every replay stage
reported zero guest resets.

![Area form exact result](evidence/flowevo-application-form-area-exact.png)

![Area form decimal result](evidence/flowevo-application-form-area-decimal.png)

This replay exposed an input adapter error. Evo's X/T/θ key produces raw
token `0xe817`. That token lies inside the adapter's generic `0xe800..0xe819`
letter range, so the older branch returned capital `X` before it reached the
dedicated X/T/θ case. The unmodified guest form stored `X`, assembled
`area(X,0,1)`, and returned `abs(X)`. The pinned FlowCE application parser
expects lowercase `x`; its host driver produces the same `abs(X)` for the
capitalized command. The adapter now checks `0xe817` first and returns
FlowCE's `KEY_CTRL_XTT`, whose source handles the context-sensitive `x`.

The [validator](../../demo/flowce/validate_xip_application_form.py) uses
the original menu and form, reads the form's first native 64-byte input
field from relocated guest RAM, and requires its bytes to begin with `x`.
It then checks the exact and decimal console text, saved screens, normal
Quit, the released allocation, and usual SmartPad. A
[Thumb instruction trace](../../demo/flowce/evidence/flowevo-application-form-native-trace.log)
shows the relocated native `Console_NewLine()` entry at `0x00e28904` while
the form submits. The Archive image remained byte-exact, and the placeholder
service count stayed at one. The
[record](../../demo/flowce/evidence/flowevo-application-form-key.json)
contains image and screen hashes. The checked image SHA-256 is
`a865bcc56d9e6b6d955708f2da7a6a09c284c83bbde9cda8d08c477740aa2871`.

## Reproduce

Build the 200 KB OS-owned XIP image with the
[OS matrix trial build flags](xip-native-os-matrix-trial.md#reproduce), then:

```powershell
python demo/flowce/validate_xip_application_form.py `
  .build/flowce/giac-guest-<run-id>
```

The [script route](xip-calculus-applications.md) separately checks five
application commands, and [another replay](xip-application-cards.md) checks
the remaining five cards. This form replay checks one function and bound
pair. A [separate replay](xip-application-steps.md) checks its four worked
step pages. Broader inputs, CE screen parity, and physical execution of the
full FlowEVO image remain open.
On the owner's OS 7.1.0.4421 calculator, the earlier full image reached the
splash but the first key led to RAM Cleared in several controlled trials.
