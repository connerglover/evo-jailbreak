---
title: Zeros and crossings in the callback build
sidebar_position: 39
---

# Zeros and crossings in the callback build

The full FlowEVO callback image now enters lists through SmartPad's shifted
bracket tokens and reaches the original FlowCE graph point picker. This is an
emulator result for TI-84 Evo OS 7.1.0.4421; the full callback image has not
been run on physical hardware.

## Reproduce

Build the [owned callback image](owned-callback-fiber-trial.md), then run:

```powershell
python demo/flowce/validate_callback_graph_roots.py <evidence_dir>
```

The replay enters `x²−1`, opens Graph and Points, then selects the two zeros
and minimum through the guest keypad. It reads the three records in FlowCE's
native key-point array and checks the selected trace coordinate. A second
run enters `plot([x,x²],x)` through the Graph template and the callback's
2nd+subtract and 2nd+plus keys. The point picker reports two points at
`(0,0)` and a crossing at `(1,1)`; selecting the crossing sets native trace
x to 1. Normal Quit restored SmartPad and released the OS allocation in
both branches, with zero guest resets and no additional placeholder service
calls.

| Input | Native key-point records | Selected trace x |
| --- | --- | ---: |
| `x²−1` | zero `(-1,0)`, minimum `(0,-1)`, zero `(1,0)` | −1, 0, 1 |
| `plot([x,x²],x)` | `(0,0)` for each curve; crossing `(1,1)` | 1 |

![Left zero of x squared minus one](evidence/flowevo-callback-graph-zero-left.png)

![Minimum of x squared minus one](evidence/flowevo-callback-graph-root-minimum.png)

![Right zero of x squared minus one](evidence/flowevo-callback-graph-zero-right.png)

![Crossing of two plotted curves](evidence/flowevo-callback-graph-crossing.png)

The [compact result](../../demo/flowce/evidence/flowevo-callback-graph-roots.json)
records exact native records, selected coordinates, screen hashes, the
tested image identity, and cleanup. The [native Evo editor check](os-shift-meanings.md)
identified `0xe412` as `[` from 2nd+subtract and `0xe413` as `]` from
2nd+plus. An earlier replay used 2nd+multiply and 2nd+subtract for those
brackets; it proved the graph path but assigned the wrong physical keys.
The corrected tokens are emulator observations; physical behavior remains
unverified.

## Limits

This checks two equations and selected points. Other graph types, numerical
edge cases, scrolling behavior, CE screen parity, and physical keypad timing
remain open. The earlier direct-mode full image cleared RAM after a key on
the owner's calculator; the callback image's physical first-key behavior is
still unknown.
