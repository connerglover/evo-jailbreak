---
title: Graph tangent, key points, area, and derivative
sidebar_position: 49
---

# Graph tangent, key points, area, and derivative

The original FlowCE graph tools now have a repeatable Evo guest replay for
`x²+1`. Starting from the upstream answer screen, calculator keys open Graph,
then the [More menu](evidence/flowevo-graph-tools-menu.png). Selecting
**Tangent line here** switches to trace mode at `x=0` and shows
[`y=1`](evidence/flowevo-graph-tools-tangent.png), the tangent of `x²+1`
there. The [Points menu](evidence/flowevo-graph-tools-points-menu.png) lists a
local minimum; selecting it jumps to the
[(0, 1) readout](evidence/flowevo-graph-tools-minimum.png). A separate More
branch opens [Area from x](evidence/flowevo-graph-tools-area-form.png), takes
bounds 0 and 1, shades the region, and shows
[`Integral = 4/3`](evidence/flowevo-graph-tools-area-result.png). This is the
expected integral of `x²+1` on that interval. **Graph f′ too** adds a
[second red curve](evidence/flowevo-graph-tools-derivative.png). The pinned
source derives `x²+1` to `2x` for this command; the guest's curve and color
group counts both rise from one to two, and the graph gains 441 red plot
pixels. The visual line is consistent with `y=2x`. This checks one derivative
graph, not numerical accuracy across the whole view or other functions.

The [validator](../../demo/flowce/validate_xip_graph_tools.py) checks the
reviewed screens, the upstream graph's `tang`, `mode`, trace-`x`, and area
bound state,
zero guest resets, no additional placeholder-service calls, and a byte-exact
Archive image. Clear returns to the answer. Normal Quit then restores usual
SmartPad and releases the category 0 OS allocation. The
[record](../../demo/flowce/evidence/flowevo-graph-tools.json) identifies the
2,027,008-byte image and result hashes.

## Reproduce

Use the [owned XIP scanner build](xip-on-interrupt-trial.md#reproduce) with
`$env:EVO_MAIN_HEAP_BYTES_TRIAL='200000'` and without
`EVO_MAIN_OOM_TRIAL`. After `probe_phase3_guest.py --main-direct` succeeds:

```powershell
python demo/flowce/validate_pic_owned_data.py .build/flowce/giac-guest-<run-id>
python demo/flowce/validate_xip_graph_tools.py .build/flowce/giac-guest-<run-id>
```

This establishes the listed graph actions for one function in the emulator.
The published CE screens were not captured for direct visual comparison.
The [separate roots replay](xip-graph-roots-trial.md) covers both zeros and
the local minimum of `x²−1` through the same original Points UI. Crossings,
other bounds, tangent accuracy away from `x=0`, broader functions, and the
full-image hardware path remain open.
