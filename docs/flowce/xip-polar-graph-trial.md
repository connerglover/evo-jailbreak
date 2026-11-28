---
title: Polar plot through original FlowCE UI
sidebar_position: 45
---

# Polar plot through original FlowCE UI

The pinned standard FlowCE source implements `plotpolar()` in
`focus_graph.cc`. The current OS-owned XIP image already includes that
native graph code. The [replay](../../demo/flowce/validate_xip_polar_graph.py)
opened **More → Other plots → Polar** in the guest UI, entered radius `2`,
selected `θ` through Forms, and evaluated `plotpolar(2,θ)`.

![FlowEVO polar circle in the Evo emulator](evidence/flowevo-polar-circle.png)

The screenshot shows a circle crossing ±2 on both axes. The replay checked
the plot area pixels, its 1,146 blue pixels and bounding box, and original
FlowCE state: graph kind `2` (polar), one curve group, one compiled function,
and parameter interval `0` to `2π`. A [native instruction
trace](../../demo/flowce/evidence/flowevo-polar-graph-native-trace.log) starts
at relocated `focus_graph_input()` entry `0x00e3e28c`. There were no new
placeholder-service calls or emulator resets. Closing the graph and quitting
restored usual SmartPad and released the OS allocation. The
[result JSON](../../demo/flowce/evidence/flowevo-polar-graph.json) pins the
image, plot pixels, and measurements.

From the repository root, with the 200 KB-heap OS-owned XIP run built as in
the [ON and memory trial](xip-on-interrupt-trial.md):

```powershell
python demo/flowce/validate_xip_polar_graph.py `
  .build/flowce/giac-guest-<run-id>
```

This validates one polar example in the emulator. It does not establish
polar editing and graph controls across inputs, visual parity with a CE
calculator, or execution of the large image on physical Evo hardware.
The adjacent Parametric tile was also tried with `plotparam([t,t²])`; the
current guest displayed [a generic graph error](evidence/flowevo-parametric-error.png).
That path remains open for diagnosis. Conics, slope fields, and other G04
cases are still unverified.
