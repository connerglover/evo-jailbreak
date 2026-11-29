---
title: Evo equation variables
sidebar_position: 4.5
---

# Evo equation variables

FlowCE reads and writes CE `y1`–`y9` equations through its file adapter. The
FlowEVO port keeps that call boundary and translates the observed CE token
stream to and from Evo OS Y variables. This page describes the tested OS
7.1.0.4421 bridge so a port can use its results without treating its private
firmware addresses as a public API.

## Data path

```mermaid
flowchart LR
  A[FlowCE File menu and store operator] --> B[CE token stream]
  B --> C[FlowEVO token bridge]
  C --> D[Evo Y variable in live OS RAM]
  D --> E[Evo Y=, Graph, guest USB]
  C -. opt-in mirror .-> F[Private EQY Archive record]
```

FlowCE's writer supplies a two-byte little-endian token length followed by
CE tokens. Evo's guest USB service exports a type-7 resource with a 16-bit
token stream and a terminating `0000`. Y1–Y9 use observed name tokens
`e840`–`e848`. The firmware lookup and vector resize calls used by the trial
are specific to this OS build; see the [native writer evidence](../flowce/xip-os-equation-export-trial.md)
for their addresses, object checks, and exact readback. The adapter rejects
unsupported tokens and invalid pointers before modifying the live equation.

| Expression | FlowCE token form | Evo Y1 token form | Checked path |
| --- | --- | --- | --- |
| `sin(X)` | `c2 58 11` | `e43f e817 e411 0000` | Native editor, import, export, Graph |
| `asin(X)` | `c3 58 11` | `e440 e817 e411 0000` | Native editor, import, export, Graph |
| `pi` | `ac` | `e40d 0000` | Native editor, import, export, Graph |
| `exp(X)` | `bf 58 11` | `e43c e410 e817 e411 e411 0000` | Simple top-level template only |
| `1/2` | `31 ef 2e 32` | `e402 e42b e403 0000` | Native editor, import, export, Graph |

The [token vocabulary](../flowce/xip-os-equation-function-tokens.md) records
the wider checked subset, including cosine, tangent, natural logarithm,
square root, change sign, and inverse trig functions. `exp(X)` needs its
extra Evo parentheses; nested exponential templates remain guarded after a
separate native editor probe showed a different closing pattern. Conversion
from complete CE `.8xy` or `.8xp` files has not been implemented.

## Lifetime and recovery

In the emulator, both a FlowEVO-written `Y1=sin(X)` and the same equation
entered in Evo's Y= editor vanished from guest USB after a fresh boot from
unchanged flash. The native Y-Vars menu rejected moving Y1 to Archive. These
are [separate checked paths](../flowce/xip-os-equation-fresh-boot.md); neither
is physical calculator evidence.

An [opt-in private mirror](../flowce/xip-os-equation-mirror-trial.md) saves a
FlowEVO-written equation as `EQY1` or `EQY9` in Archive. After a fresh boot,
the original File menu can import and evaluate those private copies. It does
not automatically repopulate the OS Y= menu. A stale-copy replay proved that
replacing live OS Y1 with `cos(X)` while `EQY1` still held `sin(X)` caused a
later File menu import to recover the older sine value. A production adapter
needs a rule for reconciling OS edits, the private mirror, and the next boot.

## Reproduce and evidence boundary

The [native token probe](../flowce/xip-os-equation-function-tokens.md#reproduce)
uses the OS editor and guest USB. The [writer guide](../flowce/xip-os-equation-export-trial.md#reproduce)
builds the native FlowEVO image and checks OS USB, Y=, and Graph. The
[full callback import](../flowce/callback-os-equation-import.md) checks five
equations from guest OS USB through the original File menu and Giac, including
a native instruction trace and normal Quit. The
[full callback export](../flowce/callback-os-equation-export.md) checks the
reverse `1=>y1` path into OS Y= and Graph. The
[mirror guide](../flowce/xip-os-equation-mirror-trial.md#reproduce) checks
fresh-boot recovery. All of those runs use the supplied OS image in the
emulator and record zero guest resets on the stated paths.

The owner's calculator on OS 7.1.0.4421 has executed smaller native hooks,
but the large FlowEVO image still clears RAM after the first splash key.
Neither this equation bridge nor its Archive mirror has passed that physical
checkpoint. Do not treat the firmware addresses, RAM layout, or emulator
storage outcome as verified hardware contracts.
