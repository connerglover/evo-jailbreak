---
title: Evo equation token vocabulary
sidebar_position: 53
---

# Evo equation token vocabulary

The [guest editor probe](../../demo/flowce/probe_os_equation_functions.py)
entered thirteen expressions as native Y1 equations on OS 7.1.0.4421
in a freshly provisioned emulator and exported each through the guest USB
service. The [checked token report](../../demo/flowce/evidence/flowevo-os-equation-functions.json)
also records Y2=2 and Y9=9, retaining resource hashes, token data and screen
hashes; the exact CBOR resources are beside it.

| Evo editor entry | Native token | Evo data tokens | FlowEVO trial |
| --- | --- | --- | --- |
| `sin(X)` | `0xe43f` | `e43f e817 e411 0000` | Imported and evaluated |
| `asin(X)` | `0xe440` | `e440 e817 e411 0000` | Imported, evaluated, and written back to OS Y1 |
| `cos(X)` | `0xe441` | `e441 e817 e411 0000` | Imported and evaluated |
| `acos(X)` | `0xe442` | `e442 e817 e411 0000` | Imported, evaluated, and written back to OS Y1 |
| `tan(X)` | `0xe443` | `e443 e817 e411 0000` | Imported and evaluated |
| `atan(X)` | `0xe444` | `e444 e817 e411 0000` | Imported, evaluated, and written back to OS Y1 |
| `ln(X)` | `0xe43b` | `e43b e817 e411 0000` | Imported and evaluated |
| `sqrt(2)` | `0xe439` | `e439 e403 e411 0000` | Imported, evaluated, and written back to OS Y1 |
| `-sqrt(2)` using change-sign | `0xe42e` then `0xe439` | `e42e e439 e403 e411 0000` | Imported, evaluated, and written back to OS Y1 |
| `1/2` | `0xe42b` for division | `e402 e42b e403 0000` | Imported, evaluated, and written back to OS Y1 |
| `pi` | `0xe40d` | `e40d 0000` | Imported, evaluated, and written back to OS Y1 |
| `e^(X)` | `0xe43c` | `e43c e410 e817 e411 e411 0000` | Imported as `exp(x)`, evaluated, and written back to OS Y1 |
| `log10((X))` | `0xe43d` | `e43d e410 e410 e817 e411 e417 e402 e401 e411 0000` | Imported and evaluated; `log10(X)` export canonicalized to `ln(X)/ln(10)` |

The sine, cosine, tangent, and natural-log tokens map to FlowCE's CE tokens
`c2`, `c4`, `c6`, and `be`. Their inverse trig neighbors map to CE
`c3`, `c5`, and `c7`. The square-root token maps to CE `bc`; the native
`e439` and CE `bc` each include the opening parenthesis. A leading CE `b0`
maps to Evo's change-sign `e42e`; the subtraction token `e429` made the OS
Graph screen report a syntax error in the rejected trial. Evo's `log` key
inserts a longer native template that encodes the base `10` as an argument.
The bridge checks that template and
maps it to FlowCE's `log10(` token, preserving the observed parentheses.
FlowCE's tokenizer emits the extended byte pair `ef 2e` for `/`; the writer
consumes that exact pair and emits Evo `e42b`. The reader accepts the Evo
division token as a CE `/` token. The native `e40d` maps to FlowCE's CE `ac`
for pi in both directions. Evo's `e^(X)` template has an explicit opening
token and two closing tokens; the bridge maps this balanced form to FlowCE's
single `exp(` token and one closing token. The first attempted one-close
mapping failed exact USB comparison and imported as `exp(x))` before it was
fixed. All thirteen native records were imported through the
[original File menu](xip-os-equation-import-trial.md) and evaluated by Giac
in the emulator. The [log replay](../../demo/flowce/evidence/flowevo-os-equation-import-log.json)
recorded editor text `log10((x))=>y1` and Giac result `ln(x)/ln(10)` with
zero guest resets. The [export replay](xip-os-equation-function-output.md)
entered `log10(X)=>y1` in FlowEVO; pinned host Giac and the guest both
canonicalized it to `ln(X)/ln(10)`, which the writer stored in OS Y1 and
graphed. The native editor's dedicated log template has different bytes.
The [square-root import](../../demo/flowce/evidence/flowevo-os-equation-import-sqrt.json)
held `sqrt(2)=>y1` in the editor and evaluated to `sqrt(2)`; the
[reverse trial](xip-os-equation-export-trial.md) wrote the same OS token
sequence from FlowEVO's original `=>y1` path. Other log bases and nested
templates are untested. A [native editor probe](../../demo/flowce/evidence/flowevo-os-equation-exp-nested.json)
of `e^(sin(X))` produced
`e43c e410 e43f e817 e411 e411 0000`, a different closing pattern from
simple `e^(X)`. A [guarded FlowEVO trial](../../demo/flowce/evidence/flowevo-os-equation-export-unsupported-nested-exp.json)
rejected `exp(sin(X))=>y1`, preserved the existing OS Y1, and created no
private shadow or guest reset. The nested template remains unported.

![Evo Y= editor showing the nested exponential probe](evidence/os-equation-exp-nested-native.png)

![Evo Graph syntax error when the rejected writer used subtraction for a leading negative](evidence/os-equation-export-wrong-minus-graph.png)

The [negative square-root import](../../demo/flowce/evidence/flowevo-os-equation-import-negative-sqrt.json)
held `-sqrt(2)=>y1` and evaluated to `-sqrt(2)`; the
[export](../../demo/flowce/evidence/flowevo-os-equation-export-negative-sqrt.json)
matched the guest editor's native token sequence and graphed below the x axis.
The [fraction import](../../demo/flowce/evidence/flowevo-os-equation-import-fraction.json)
held `1/2=>y1` and evaluated to `1/2`; the
[fraction export](../../demo/flowce/evidence/flowevo-os-equation-export-fraction.json)
matched the native Y= token sequence and graphed at 0.5.
The [inverse trig output trial](xip-os-equation-function-output.md) wrote
`asin(X)`, `acos(X)`, and `atan(X)` into native Y1; each matched its separate
OS editor resource and graphed with the expected domain or curve.
The [pi import](../../demo/flowce/evidence/flowevo-os-equation-import-pi.json)
evaluated to `pi`, and the [pi export](../../demo/flowce/evidence/flowevo-os-equation-export-pi.json)
matched the native Y= token bytes and graphed near y=3.14.
The [exponential import](../../demo/flowce/evidence/flowevo-os-equation-import-exp.json)
evaluated `exp(x)`, and the [exponential export](../../demo/flowce/evidence/flowevo-os-equation-export-exp.json)
matched the OS editor's bytes and graphed the rising curve.
The [function output trial](xip-os-equation-function-output.md) also wrote
`sin(X)`, `cos(X)`, `tan(X)`, and `ln(X)` from FlowEVO into Evo Y1 and
checked their OS USB tokens and Graph curves.

![Giac result for the imported Evo fraction](evidence/os-equation-import-fraction-evaluated.png)

![Giac result for the imported negative square root](evidence/os-equation-import-negative-sqrt-evaluated.png)

![Giac result for the imported Evo square root](evidence/os-equation-import-sqrt-evaluated.png)

![Giac result for the imported Evo log template](evidence/os-equation-log-evaluated.png)

## Y name tokens

The same guest editor set Y2=2 and Y9=9. Their exported names were
`0xe841` and `0xe848`, following Y1's `0xe840`. The native reader maps
the FlowCE menu's Y1–Y9 choices to this range. The
[Y2 import](../../demo/flowce/evidence/flowevo-os-equation-import-y2.json)
produced `2=>y2` and then `2`; the
[Y9 import](../../demo/flowce/evidence/flowevo-os-equation-import-y9.json)
produced `9=>y9` and then `9`. Both used the original File menu, native
lookup and Giac with zero emulator resets. The intermediate slots and Y0
remain untested.

![Giac result for an imported Evo OS Y9](evidence/os-equation-y9-evaluated.png)

## Reproduce

```powershell
python demo/flowce/probe_os_equation_functions.py
python demo/flowce/probe_os_equation_exp_nested.py .build/flowce/os-equation-functions-<printed-run-id>
```

The script provisions a fresh guest, enters each expression through Evo's
Y= editor, exports the type-7 resource through guest USB, and checks the
expected name, token sequence, resource size and zero resets. It prints a
working directory under `.build/flowce/` and retains the compact results
under `demo/flowce/evidence/`.

This is emulator evidence for one OS version. The function token bridge
has not run on the owner's calculator, where the larger FlowEVO image still
clears RAM after its first splash key.
