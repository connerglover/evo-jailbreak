---
title: Core math through FlowEVO menus
sidebar_position: 48
---

# Core math through FlowEVO menus

Eight cases from the pinned [Phase 0 math corpus](../../demo/flowce/phase0_math.tsv)
now run through the original FlowCE `main1()` UI in the Evo guest emulator.
Each starts from a fresh copy of the same installed Archive image. Calculator
keys enter the expression, open the upstream menu, and evaluate the selected
action. The [validation record](../../demo/flowce/evidence/flowevo-core-math-parity.json)
compares the resulting upstream console rows against the pinned host Giac
output, records formatting and route differences, checks the reviewed answer screens, and confirms normal Quit and OS
memory release after the final case.

| Case | Guest route | Console result | Reviewed screen |
| --- | --- | --- | --- |
| `factor(x^2-1)` | Enter `x²−1`; F1 Algebra → Factor | `(x-1)*(x+1)` | [Factor answer](evidence/flowevo-core-factor2.png) |
| `diff(x^3,x)` | Enter `x³`; calculus menu → derivative | `3*x^2` | [Derivative answer](evidence/flowevo-core-diff3.png) |
| `integrate(x,x)` | Enter `x`; calculus menu → integral | `x^2/2` | [Integral answer](evidence/flowevo-core-intx.png) |
| `integrate(1/(x+1),x)` | Enter a fraction; calculus menu → integral | `ln(abs(x+1))` | [Logarithmic answer](evidence/flowevo-core-intfrac.png) |
| `partfrac(1/(x^2-1))` | Enter a fraction; F1 Algebra → Partial fractions | `1/(2*(x-1))-1/(2*(x+1))` | [Partial fractions answer](evidence/flowevo-core-partfrac.png) |
| `solve(x^2=2,x)` | Enter `x²=2` using F4 Forms → `=` | `x=-sqrt(2), x=sqrt(2)` | [Solutions](evidence/flowevo-core-solve.png) |
| `normal((x^2-1)/(x-1))` | Enter the raw rational expression | `x+1` | [Simplified answer](evidence/flowevo-core-normal.png) |
| `sin(pi/2)` | Use Sin, the forms menu's π, and a fraction | `1` | [Trig answer](evidence/flowevo-core-sinpi.png) |

The host corpus uses lowercase `x`, and the corrected FlowEVO X/T/θ key
enters lowercase `x`. The older adapter inserted capital `X`; the
[Area form replay](xip-application-form-key.md) exposed why that mattered.
The two integrals' history results match Giac's host output, while the
original answer view visibly adds **`+ C`** for each indefinite integral.
That display behavior is checked by the reviewed screen fixtures, not inferred
from the console text alone. Partial fractions has a **text formatting
difference**: the host record uses `1/2/(x-1)`, while the guest history uses
`1/(2*(x-1))`. These are the same fraction by elementary algebra, but the
validator records `host_text_match: false`. Entering `x²=2` directly invokes
FlowCE's equation solver and shows `x=−√2, x=√2` instead of the host's bare
list of roots. The rational case reaches `x+1` through ordinary evaluation.
A later [downloaded-script replay](xip-script-normal-trial.md) runs the
explicit `normal(...)` command through the native File menu, while typing
that command in the editor remains untested. The published CE UI has not
been captured, so these are not yet
confirmed CE/Evo visual differences.

## Reproduce

Use the [owned XIP scanner build](xip-on-interrupt-trial.md#reproduce) with
`$env:EVO_MAIN_HEAP_BYTES_TRIAL='200000'` and without
`EVO_MAIN_OOM_TRIAL`. After `probe_phase3_guest.py --main-direct` succeeds:

```powershell
python demo/flowce/validate_pic_owned_data.py .build/flowce/giac-guest-<run-id>
python demo/flowce/validate_xip_core_math_parity.py .build/flowce/giac-guest-<run-id>
```

The validator checks the original Archive image remains byte-exact, each
guest step has zero resets, and none of the eight cases increments the
placeholder-service counter beyond its startup value of one. Quit restores
usual SmartPad and releases the category 0 OS allocation. It does not claim the published CE application's
screens were captured for visual comparison. These cases are emulator-only;
full feature parity, other calculus methods, and execution of this large
image on physical Evo hardware remain open.
