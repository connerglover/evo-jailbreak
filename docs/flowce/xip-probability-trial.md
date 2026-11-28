---
title: FlowEVO probability screen trial
sidebar_position: 42
---

# FlowEVO probability screen trial

The pinned FlowCE v2.4 steps build implements its probability screens in
`focus_stats.cc` and `prob_math.h`. This trial drives the original normal,
inverse-normal, and binomial views through the Evo guest keypad. The curves,
shading, numeric fields, and displayed probabilities come from the native
Arm build of that source.

## Reproduce

Build the [OS-owned XIP image](xip-archive-named-trial.md#reproduce) first.
From the repository root:

```powershell
python demo/flowce/validate_xip_probability.py .build/flowce/giac-guest-<run-id>
```

The validator opens **More → Probability** from the calculator UI, then
uses the original F3 inverse tab and F1 distribution selector. It pins
screenshots for all three views, checks that no placeholder OS-service call
was added, and verifies the archived executable was unchanged.

## Observed result

The default normal distribution `N(0, 1)` displays
`P(-1 ≤ X ≤ 1) = 0.6827`. The host reference is
`erf(1/√2) = 0.6826894921370857`:

![FlowEVO normal probability from minus one to one](evidence/flowevo-prob-normal.png)

F3 **inverse** at area `0.95` displays `x = 1.645`. The independent
normal quantile is `1.6448536269514715`:

![FlowEVO inverse normal area 0.95](evidence/flowevo-prob-inverse.png)

F1 **distribution → Binomial** displays the default `B(10, 0.5)` with
`P(2 ≤ X ≤ 5) = 0.6123`. Summing the exact binomial terms gives
`627/1024 = 0.6123046875`:

![FlowEVO binomial probability from two through five](evidence/flowevo-prob-binomial.png)

The guest placeholder-service counter stayed at **59** across all three
screens; all stages had zero emulator resets. The
[checked record](../../demo/flowce/evidence/flowevo-xip-probability.json)
contains the independent values and screenshot hashes.

## Limits

This is emulator evidence for three pinned inputs. Physical execution of
the full image, CE pixel parity, other distributions and tails, inverse
edge cases, confidence intervals, hypothesis tests, precision over the
input range, and long-session stability remain open. Screenshot hashes pin
the exact emulator image and require review when the UI intentionally
changes.
