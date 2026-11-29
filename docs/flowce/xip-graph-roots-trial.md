---
title: Graph key points and crossings
sidebar_position: 50
---

# Graph key points and crossings

This replay checks the pinned FlowCE v2.4 graph's original **Points** menu
with `x²−1` and a two-curve `plot([x,x²],x)`. It runs the same 2,027,008-byte FlowEVO image as the other
owned-memory XIP trials on Evo OS 7.1.0.4421. The script sends calculator
keys to the emulator's guest, rather than calling the graph analysis from
the host.

## Reproduce

Build and validate the [owned XIP scanner image](xip-on-interrupt-trial.md#reproduce)
with a 200,000-byte heap, direct polling, and no OOM trial. Then run:

```powershell
python demo/flowce/validate_xip_graph_roots.py .build/FlowCE/giac-guest-<run-id>
```

The command starts from the guest's saved answer screen, enters `x²−1` with
the X/T/θ key, opens **Graph**, then **Points**. It separately selects every
detected point and follows the last branch through normal Quit. A second run
uses Graph's original `plot(expr,x)` template to enter `plot([x,x²],x)`,
opens **Points**, scrolls to the crossing, selects it, and quits. It records
screens, guest states, flash copies, and `graph-roots-verify.json` in the run
directory.
The input now uses 2nd+subtract for `[` and 2nd+plus for `]`, matching the
[stock Evo editor replay](os-shift-meanings.md). The earlier diagnostic used
the wrong physical chords even though its adapter produced the bracket
characters.

## Observed guest behavior

The original [Points menu](evidence/flowevo-graph-roots-points.png) initially
shows the left zero and minimum. Moving down one more row
[scrolls to the right zero](evidence/flowevo-graph-roots-scroll.png); it was
below the first visible page, not absent from the result. Selecting each row
gave these [left zero](evidence/flowevo-graph-roots-zero-left.png),
[minimum](evidence/flowevo-graph-roots-minimum.png), and
[right zero](evidence/flowevo-graph-roots-zero-right.png) trace screens:

| Point | Native coordinate | Native kind bits | Trace x | Displayed name |
| --- | --- | --- | --- | --- |
| Left zero | `(-1, 0)` | `1` | `-1` | Zero |
| Minimum | `(0, -1)` | `10` | `0` | Local min |
| Right zero | `(1, 0)` | `1` | `1` | Zero |

The validator reads the upstream graph's `NK` count and `K_` point array from
the guest's relocated data. It requires exactly those three sorted points,
checks the native trace mode and x coordinate after each selection, compares
all seven reviewed screen hashes, and checks that no additional placeholder
service was called. The executable Archive image remained byte-exact. Every
stage reported zero guest-requested resets; the final Quit restored normal
SmartPad and released the OS allocation. The tested image SHA-256 was
`a865bcc56d9e6b6d955708f2da7a6a09c284c83bbde9cda8d08c477740aa2871`.
The [recorded result](../../demo/flowce/evidence/flowevo-graph-roots.json)
includes the three native point entries and all checked screen hashes.

The [two-curve graph](evidence/flowevo-graph-crossing-graph.png) shows blue
`y=x` and red `y=x²`. The [Points menu](evidence/flowevo-graph-crossing-scroll.png)
has two separate origin entries, one for each curve, and a `(1,1)` Crossing
below the first visible page. Selecting that row enters [trace mode](evidence/flowevo-graph-crossing-selected.png)
with `x=1`, `y=1`, and `Crossing (1,1)` displayed. The native array contained
two graph groups, two functions, and these three key points:

| Point | Coordinate | Kind bits | Curve index |
| --- | --- | --- | --- |
| First origin | `(0,0)` | `35` | `0` |
| Second origin | `(0,0)` | `11` | `1` |
| Crossing | `(1,1)` | `32` | `0` |

All six crossing screens matched reviewed hashes. The native selection state
had trace mode `1` and x coordinate `1`; the placeholder count did not rise.
The Archive image stayed byte-exact, the guest reported zero resets, and normal
Quit released the OS allocation and restored SmartPad. The crossing data is in
the same [recorded result](../../demo/flowce/evidence/flowevo-graph-roots.json).

This extends the earlier [graph-tools replay](xip-graph-tools-trial.md), which
checked the tangent, one minimum, area, and derivative of `x²+1`. It covers
two polynomial cases and four key-point selections. CE screen appearance,
broader functions, numerical accuracy near repeated or non-polynomial roots,
and the full-image first-key failure reported on physical hardware remain open.
