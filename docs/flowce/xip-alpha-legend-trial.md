---
title: Complete Evo Alpha legend replay
sidebar_position: 45
---

# Complete Evo Alpha legend replay

The Evo has a different physical Alpha layout from the TI-84 Plus CE. The
direct FlowEVO adapter translates those Evo matrix positions to FlowCE's
character codes. This replay covers every letter and the five other Alpha
characters shown by the Evo keypad audit.

## Reproduce

Build the direct, OS-owned XIP image with the flags in the
[RTC trial](xip-rtc-set-trial.md#reproduce), then run:

```powershell
python demo/flowce/validate_xip_alpha_legend.py .build/flowce/giac-guest-<run-id>
```

The validator starts 31 independent copies of the original FlowCE editor
state. Each receives Alpha followed by one physical key through the guest
keypad. It reads the native returned code, return count, and 2nd/Alpha state
from OS-owned RAM. Every case must return exactly two keys, consume Alpha,
and avoid a guest reset.

| Alpha letters | Physical Evo keys |
| --- | --- |
| A–G | MATH, n/d, PRGM, ^, SIN, COS, TAN |
| H–N | ÷, x², comma, (, ), ×, LOG |
| O–U | 7, 8, 9, −, LN, 4, 5 |
| V–Z | 6, +, STO, 1, 2 |

The five other checked results are θ from **3**, space from **0**, colon
from **.**, question mark from **(−)**, and double quote from **TOGGLE**.
The [machine-readable result](../../demo/flowce/evidence/flowevo-alpha-legend.json)
records all 31 codes for image SHA-256
`38c1cd7381b3ddc84e2bbd0e5a7dd4ea4878c7992ba32df8f4674bcacf041c6b`.
All 31 guest cases passed. The source of the positions is the sibling
emulator's OS 7.1.0.4421 keypad audit; this replay confirms what the native
FlowEVO adapter did in the emulator. It does not establish physical direct
keypad access or the full-image first-key path on the calculator.
