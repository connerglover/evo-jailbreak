---
title: Graph tools in the callback build
sidebar_position: 38
---

# Graph tools in the callback build

The full FlowEVO callback image reaches four original FlowCE graph tools
through the TI-84 Evo guest keypad. The result is limited to the emulator
with OS 7.1.0.4421. No physical full-image graph test has been run.

## Reproduce

Build and validate the [owned callback image](owned-callback-fiber-trial.md),
then run:

```powershell
python demo/flowce/validate_callback_graph_tools.py <evidence_dir>
```

The replay enters `x²+1`, opens Graph from the answer row, and branches
the same saved guest state into four controls. It inspects the original
viewer's native mode, tangent flag, trace coordinate, area bounds, curve
count, and color group count. It also checks that the second plotted curve
contains red pixels. The unresolved-service counter did not increase.
Every guest stage reported zero resets; normal Quit restored SmartPad and
released the OS allocation.

| Tool | Checked result |
| --- | --- |
| Tangent at x=0 | `y=1`; native tangent flag and trace mode set |
| Local minimum | `(0,1)` at x=0 |
| Shaded area, 0 to 1 | `Integral = 4/3`; native bounds 0 and 1 |
| Derivative overlay | Curve count 1→2, color groups 1→2, 441 red plot pixels |

![Tangent at x=0](evidence/flowevo-callback-graph-tangent.png)

![Local minimum](evidence/flowevo-callback-graph-minimum.png)

![Area under the curve](evidence/flowevo-callback-graph-area.png)

![Derivative overlay](evidence/flowevo-callback-graph-derivative.png)

The [compact result](../../demo/flowce/evidence/flowevo-callback-graph-tools.json)
records the checked image hash, screen hashes, native values, and cleanup
result. The paired [control replay](callback-graph-controls.md) checks pan,
zoom, and trace movement in the same callback image.

## Limits

These are selected actions for one function. Other functions, menu choices,
table navigation, physical keypad timing, and CE visual parity remain
unverified. The earlier direct-mode full image reset RAM after its first
physical key, and this callback image has not had that hardware test.
