---
title: Slope field and implicit conic graphs
sidebar_position: 47
---

# Slope field and implicit conic graphs

The pinned standard FlowCE source implements slope fields and implicit
equations in `focus_graph.cc`. The current OS-owned XIP image carries that
native code. The [guest replay](../../demo/flowce/validate_xip_field_conic_graphs.py)
exercised both through the original **More → Other plots** menu:

- **Slope field:** selected Slope field and entered `plotfield(X)`. The
  [screen](evidence/flowevo-slope-field.png) shows horizontal segments at
  x=0, downward slopes to the left, and upward slopes to the right. Native
  state records graph kind `3`, one compiled function, and 165 segments.
- **Implicit conic:** selected Function, entered `X²+y²=4` in its expression
  box and `X` in its variable box. The
  [screen](evidence/flowevo-implicit-conic.png) shows a radius-2 circle.
  Native state records graph kind `0`, two compiled branches, and one color
  group for the equation.

Both replays traced the relocated `focus_graph_input()` Thumb entry at
`0x00e3e28c` ([field trace](../../demo/flowce/evidence/flowevo-field-graph-native-trace.log),
[conic trace](../../demo/flowce/evidence/flowevo-conic-graph-native-trace.log)).
The validated plot-area pixels, state values, and image hash are in the
[result JSON](../../demo/flowce/evidence/flowevo-field-conic-graphs.json).
No new placeholder-service calls or emulator resets occurred. Each case
closed the graph, quit the original FlowCE loop, restored usual SmartPad,
and released its OS-owned allocation.

From the repository root, with the same 200 KB-heap OS-owned XIP run used
for the [polar replay](xip-polar-graph-trial.md):

```powershell
python demo/flowce/validate_xip_field_conic_graphs.py `
  .build/flowce/giac-guest-<run-id>
```

These are one slope field and one equation case in the emulator. They do not
establish complete graphing behavior, CE visual parity, or full-image
execution on physical Evo hardware.
