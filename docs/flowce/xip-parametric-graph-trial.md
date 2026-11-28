---
title: Parametric plot through original FlowCE UI
sidebar_position: 46
---

# Parametric plot through original FlowCE UI

The [replay](../../demo/flowce/validate_xip_parametric_graph.py) opened
**More → Other plots → Parametric** in the guest, entered the coordinate
pair `t,t²` inside the first list box, then entered `t` in the parameter
box. This submitted `plotparam([t,t²],t)` to the pinned FlowCE native graph.

![FlowEVO parametric parabola in the Evo emulator](evidence/flowevo-parametric-parabola.png)

The screenshot shows the resulting parabola. The replay checked its plot
pixels, 388 blue pixels and bounding box, and original FlowCE graph state:
kind `1` (parametric), one curve group, two compiled coordinate functions,
and parameter interval `0` to `2π`. A [native instruction
trace](../../demo/flowce/evidence/flowevo-parametric-graph-native-trace.log)
starts at relocated `focus_graph_input()` entry `0x00e3e28c`. No new
placeholder-service calls or emulator resets occurred. Closing the graph
and quitting restored usual SmartPad and released the OS allocation. The
[result JSON](../../demo/flowce/evidence/flowevo-parametric-graph.json) pins
the image and plot measurements.

From the repository root, with the same 200 KB-heap OS-owned XIP image as the
[polar replay](xip-polar-graph-trial.md):

```powershell
python demo/flowce/validate_xip_parametric_graph.py `
  .build/flowce/giac-guest-<run-id>
```

An earlier manual input entered only `t` inside the first list box and
`t²` in the parameter box. The console recorded `plotparam([t],t²)`, which
correctly showed a graph error. That was a test-input mistake, not evidence
of a broken parametric renderer. This replay proves one valid example in
the emulator; broader expressions, controls, CE visual comparison, and
physical execution remain unverified.
