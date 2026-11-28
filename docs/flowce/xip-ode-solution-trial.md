---
title: ODE solution curve
sidebar_position: 49
---

# ODE solution curve

The [guest replay](../../demo/flowce/validate_xip_ode_solution.py) opened
FlowEVO's original **More → Other plots → Solution curve** command, entered
`plotode(X)`, then chose **Points → Solution through a point** and entered
`(0,0)`. The [screen](evidence/flowevo-ode-solution.png) shows the slope field
and a blue solution curve, consistent with `y=x²/2`.

The emulator traced the relocated original `solve_ode(int)` Thumb entry at
`0x00e352fc` ([native trace](../../demo/flowce/evidence/flowevo-ode-solution-native-trace.log)).
Native graph state changed from zero to one solution, retained 165 field
segments and graph kind `3`, and stored initial point `(0,0)`. The
[result JSON](../../demo/flowce/evidence/flowevo-ode-solution.json) records
the plot-area pixel hash and unchanged placeholder-call count. The replay
used the OS-owned 200 KB heap and the archived XIP image, without a reset.
It closed the graph, quit the original FlowCE loop, restored usual SmartPad,
and traced release of the OS-owned allocation.

From the repository root, with the 200 KB-heap OS-owned XIP run described in
the [polar replay](xip-polar-graph-trial.md):

```powershell
python demo/flowce/validate_xip_ode_solution.py `
  .build/flowce/giac-guest-<run-id>
```

This verifies one ODE and one initial point in the emulator. It does not
establish all ODE syntax, interactions, CE visual parity, or execution of
this full image on physical Evo hardware. The physical XIP alignment check
is [separate](hardware-xip-alignment-probe.md).
